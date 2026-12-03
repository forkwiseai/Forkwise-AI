---
name: ship
title: Take a site live (Forkwise Ship)
category: Ship
description: Put a website or backend online end to end - prove the domain is the owner's, plan and add DNS records and sub domains, build and audit the site, deploy a backend to a server with HTTPS, then check the live result. Use when the user wants their site on a domain, a sub domain, or a server.
---
# Forkwise Ship: from a folder to a verified live address

Use the `ship` tool for every domain, DNS, audit, header and server step. Do not guess DNS values from memory and do not
paste long shell scripts: the tool returns exact, checked results.

## Rules
1. Never ask for or accept a registrar password, a server root password or a private key in chat. If a step needs a login, tell the owner
   where to click, or use the Cloudflare token the owner saved in Settings (the tool uses it without showing it to you).
2. Prove ownership first (`domain_add`, owner adds the TXT record, `domain_verify`). Do not touch DNS plans for a domain the owner has not proved.
3. `apply` is a dry run unless `confirm` is true. Show the owner the exact records, wait for a clear yes, then run it with `confirm: true`.
   It never deletes. If it reports a conflict, tell the owner which record blocks it; do not look for a way around it.
4. DNS takes time. After any change use `check` (two independent resolvers) and say plainly when it still disagrees. Do not claim it works until `check` is all ok and `live` passes.
5. Be honest about what was and was not verified. A passing audit is not a security guarantee.

## The order of work
1. **Build** the site (`npm run build` or the project's build). Run `ship audit path=<project>`. Fix every error and every warn that matters
   (missing title or viewport, mixed content, heavy images, no robots, sitemap or 404). Run again until `ready` is true.
2. **Headers.** `ship headers target=<netlify|cloudflare-pages|vercel|nginx|caddy>` writes security headers and caching. The CSP is report-only first;
   tell the owner to tighten it after reading reports.
3. **Domain.** `domain_add`, owner adds the TXT record, `domain_verify`. Then `inspect` to read what exists today: leftover records, mail setup (SPF, DMARC),
   dangling CNAMEs (a takeover risk). Fix or warn.
4. **Records.** `plan` with the provider, the hosts (`@`, `www`, and any sub domain such as `app`, `blog`, `api`) and the target. Show the records.
   If the owner linked Cloudflare, `apply` (dry run, then confirm). Otherwise give the records to add by hand. Then `check`.
5. **Backend on a server.** `bundle kind=node|python|static name=<app> domain=<domain> port=<port> start="<command>" database=<sqlite|postgres>` writes `deploy/`:
   Dockerfile (non-root, health check), docker-compose, Caddy (automatic HTTPS, www redirect, security headers), `deploy.sh` (firewall 22/80/443, health wait),
   `backup.sh`, a CI workflow that deploys over SSH using repository secrets, `.env.example` and DEPLOY.md. Make sure the app has `GET /health` that returns 200.
   Forkwise does not log in to the server; the owner copies the folder and runs `deploy.sh`. Plan the A record with provider `server`.
6. **Prove it.** `live` on the domain: HTTPS redirect, certificate days left, headers, canonical host (www versus root), speed. Fix what it lists and run it again.

## Sub domains
A sub domain is just another host in `plan` (`hosts: ["app"]`). Point each to its own target. Remove the sub domain's old records first. Wildcards (`*`) only when the owner asks.
For several apps on one server, give each its own bundle name and port and one Caddy block per host.

## What to tell the owner
Short: what is live, the address, the score from `live`, what is still open (for example "www still points to the old host"), and when certificates expire.
