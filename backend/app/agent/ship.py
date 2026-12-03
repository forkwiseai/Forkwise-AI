"""Forkwise Ship: take a site from a folder to a live, verified, safe address.

What it does, in plain checks that no model can talk its way past:
  - proves a person owns a domain (a TXT record only the owner can add), and remembers it
  - reads a domain's real DNS (A, CNAME, MX, SPF, DMARC, CAA, dangling CNAMEs) and says what is wrong
  - plans the exact records for Vercel, Netlify, GitHub Pages, Cloudflare Pages or your own server, for the
    apex and any sub domains, then checks them on two independent resolvers
  - adds the records through the person's own Cloudflare token (dry run first, never deletes anything)
  - audits a built site (SEO, accessibility basics, mixed content, missing files, heavy assets)
  - writes a complete server bundle for a backend (Docker, Caddy with automatic HTTPS, firewall, health check,
    backups, CI deploy over SSH) and security header files for any host
  - checks a live URL: HTTPS redirect, certificate, headers, canonical host, speed

Forkwise never asks for or stores a registrar password. DNS changes by Forkwise only use a Cloudflare API token
that the person pasted into Settings, sealed in the vault. Every outgoing request to a person-supplied host is
refused if it would reach a private address (no server-side request forgery)."""
import asyncio
import hashlib
import hmac
import ipaddress
import json
import re
import shlex
import socket
import ssl
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app import db, vault
from app.agent import web

RESOLVERS = ["https://cloudflare-dns.com/dns-query", "https://dns.google/resolve"]
TYPES = {"A": 1, "NS": 2, "CNAME": 5, "MX": 15, "TXT": 16, "AAAA": 28, "CAA": 257}
LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
MULTI_SUFFIX = {"co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au", "co.nz", "co.jp", "com.br", "co.za", "com.tr", "com.sa", "co.in",
                "co.ir", "ac.ir", "org.ir", "net.ir", "gov.ir", "sch.ir", "com.cn", "com.mx", "com.ar", "co.kr", "com.sg", "com.hk", "co.id"}
BLOCKED_SUFFIX = (".local", ".localhost", ".internal", ".lan", ".home", ".corp", ".test", ".example", ".invalid", ".onion")
MAX_DOMAINS = 30
AGENT = "ForkwiseShip/1.0 (+https://forkwiseai.com)"


# ── names ─────────────────────────────────────────────────────────────────────

def is_ip(value):
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def normalize_domain(text):
    value = str(text or "").strip().lower()
    value = re.sub(r"^[a-z][a-z0-9+.-]*://", "", value)
    value = value.split("/")[0].split("?")[0].split("#")[0].split("@")[-1]
    value = value.split(":")[0].rstrip(".")
    if not value or len(value) > 253:
        raise ValueError("Give a domain such as example.com.")
    if is_ip(value):
        raise ValueError("That is an IP address. Give a domain name such as example.com.")
    try:
        value = value.encode("idna").decode("ascii")
    except UnicodeError:
        raise ValueError("That domain name has characters it cannot use.")
    labels = value.split(".")
    if len(labels) < 2 or not all(LABEL.match(label) for label in labels) or labels[-1].isdigit():
        raise ValueError("That does not look like a valid domain. Example: shop.example.com")
    if value.endswith(BLOCKED_SUFFIX) or value == "localhost":
        raise ValueError("Private or reserved names cannot be used here.")
    return value


def apex_of(domain):
    labels = domain.split(".")
    tail2 = ".".join(labels[-2:])
    if tail2 in MULTI_SUFFIX and len(labels) >= 3:
        return ".".join(labels[-3:])
    return tail2


def zone_candidates(domain):
    labels = domain.split(".")
    found = []
    for index in range(len(labels) - 1):
        name = ".".join(labels[index:])
        if name not in MULTI_SUFFIX:
            found.append(name)
    return found


def fqdn(host, domain):
    host = str(host or "@").strip().lower().rstrip(".")
    if host in ("", "@", domain):
        return domain
    if host.endswith("." + domain):
        host = host[:-(len(domain) + 1)]
    for label in host.split("."):
        if not LABEL.match(label) and label != "*":
            raise ValueError("Bad host name: " + host)
    return host + "." + domain


# ── ownership proof ───────────────────────────────────────────────────────────

def verify_token(user_id, domain):
    digest = hmac.new(vault.signing_key(), ("domain:" + user_id + ":" + domain).encode("utf-8"), hashlib.sha256).hexdigest()
    return "forkwise-verify=" + digest[:24]


def verify_host(domain):
    return "_forkwise." + domain


def start_verify(user_id, domain):
    domain = normalize_domain(domain)
    row = db.one_row("SELECT * FROM domains WHERE user_id = ? AND domain = ?", (user_id, domain))
    if row is None:
        count = db.one_row("SELECT COUNT(*) AS n FROM domains WHERE user_id = ?", (user_id,))["n"]
        if count >= MAX_DOMAINS:
            raise ValueError("You can add up to " + str(MAX_DOMAINS) + " domains.")
        db.insert("domains", {"id": db.new_id("dm_"), "user_id": user_id, "domain": domain, "token": verify_token(user_id, domain), "verified_at": 0, "created_at": db.now()})
        row = db.one_row("SELECT * FROM domains WHERE user_id = ? AND domain = ?", (user_id, domain))
    return public_domain(row)


async def check_verify(user_id, domain):
    domain = normalize_domain(domain)
    row = db.one_row("SELECT * FROM domains WHERE user_id = ? AND domain = ?", (user_id, domain))
    if row is None:
        raise ValueError("Start verification first: this domain is not in your list.")
    expected = verify_token(user_id, domain)
    seen = []
    matched = []
    for resolver in range(len(RESOLVERS)):
        answer = await lookup(verify_host(domain), "TXT", resolver)
        values = [item["data"] for item in answer["answers"] if item["type"] == "TXT"]
        seen.append(values)
        matched.append(expected in values)
    if all(matched):
        if not row["verified_at"]:
            db.update("domains", "id", row["id"], {"verified_at": db.now()})
        return {"verified": True, "domain": domain, "message": "Verified. You control " + domain + "."}
    if any(matched):
        return {"verified": False, "domain": domain, "message": "One resolver sees the record and another does not yet. DNS is still spreading; try again in a few minutes."}
    return {"verified": False, "domain": domain, "message": "The TXT record was not found yet.", "add": {"type": "TXT", "name": verify_host(domain), "value": expected}, "seen": seen[0][:5]}


def public_domain(row):
    return {"id": row["id"], "domain": row["domain"], "verified": bool(row["verified_at"]), "verified_at": row["verified_at"],
            "record": {"type": "TXT", "name": verify_host(row["domain"]), "value": row["token"]}}


def is_verified(user_id, domain):
    domain = normalize_domain(domain)
    for name in zone_candidates(domain):
        row = db.one_row("SELECT verified_at FROM domains WHERE user_id = ? AND domain = ?", (user_id, name))
        if row and row["verified_at"]:
            return True
    return False


# ── DNS over HTTPS ────────────────────────────────────────────────────────────

def clean_txt(text):
    parts = re.findall(r'"((?:[^"\\]|\\.)*)"', text)
    return "".join(parts) if parts else text.strip('"')


async def lookup(name, rtype, resolver=0):
    """One DNS question over HTTPS. Returns {"status": rcode, "answers": [{"type","data","ttl"}]}. Tests replace this function."""
    errors = []
    order = [resolver % len(RESOLVERS)] + [index for index in range(len(RESOLVERS)) if index != resolver % len(RESOLVERS)]
    for index in order:
        try:
            async with httpx.AsyncClient(timeout=8, headers={"accept": "application/dns-json", "User-Agent": AGENT}) as client:
                reply = await client.get(RESOLVERS[index], params={"name": name, "type": rtype})
            data = reply.json()
        except (httpx.HTTPError, ValueError) as problem:
            errors.append(type(problem).__name__)
            continue
        names = {value: key for key, value in TYPES.items()}
        answers = []
        for item in data.get("Answer") or []:
            kind = names.get(item.get("type"))
            if not kind:
                continue
            text = str(item.get("data") or "")
            text = clean_txt(text) if kind == "TXT" else text.rstrip(".") if kind in ("CNAME", "NS") else text
            answers.append({"type": kind, "data": text.strip(), "ttl": item.get("TTL", 0)})
        return {"status": data.get("Status", 0), "answers": answers}
    raise ValueError("DNS lookup failed (" + ", ".join(errors or ["no resolver answered"]) + "). Try again in a moment.")


def values(answer, rtype):
    return [item["data"] for item in answer["answers"] if item["type"] == rtype]


PROVIDERS_BY_NS = [("cloudflare", "Cloudflare"), ("awsdns", "Amazon Route 53"), ("googledomains", "Google"), ("google", "Google Cloud DNS"), ("azure-dns", "Azure DNS"),
                   ("domaincontrol", "GoDaddy"), ("namecheap", "Namecheap"), ("registrar-servers", "Namecheap"), ("vercel-dns", "Vercel"), ("nsone", "NS1"),
                   ("digitalocean", "DigitalOcean"), ("hetzner", "Hetzner"), ("netlify", "Netlify"), ("porkbun", "Porkbun"), ("gandi", "Gandi"), ("ovh", "OVH")]


def provider_from_ns(servers):
    text = " ".join(servers).lower()
    for needle, label in PROVIDERS_BY_NS:
        if needle in text:
            return label
    return ""


def issue(level, code, text):
    return {"level": level, "code": code, "text": text}


def spf_problems(txts, has_mail):
    spf = [item for item in txts if item.lower().startswith("v=spf1")]
    out = []
    if len(spf) > 1:
        out.append(issue("error", "spf_many", "More than one SPF record. Mail servers treat this as an error; merge them into one."))
    if not spf:
        if has_mail:
            out.append(issue("warn", "spf_missing", "This domain receives mail but has no SPF record, so its mail is easier to fake and more likely to land in spam."))
        return out
    record = spf[0].lower()
    if re.search(r"[\s]\+all\b|\s\?all\b", record) or record.endswith(" +all") or record.endswith(" ?all"):
        out.append(issue("error", "spf_open", "SPF ends with +all or ?all, which lets anyone send as this domain."))
    elif " -all" not in record and " ~all" not in record and "redirect=" not in record:
        out.append(issue("warn", "spf_no_all", "SPF does not end with ~all or -all."))
    lookups = len(re.findall(r"\b(include:|a\b|mx\b|ptr\b|exists:|redirect=)", record))
    if lookups > 10:
        out.append(issue("warn", "spf_lookups", "SPF may need more than 10 DNS lookups, which makes it fail."))
    return out


def dmarc_problems(txts):
    found = [item for item in txts if item.lower().startswith("v=dmarc1")]
    if not found:
        return [issue("warn", "dmarc_missing", "No DMARC record. Add _dmarc with v=DMARC1; p=none; rua=mailto:you@your-domain to start watching spoofing.")]
    policy = re.search(r"\bp=(\w+)", found[0].lower())
    if policy and policy.group(1) == "none":
        return [issue("info", "dmarc_none", "DMARC is only monitoring (p=none). Move to quarantine once reports look clean.")]
    return []


async def inspect(domain):
    domain = normalize_domain(domain)
    names = ["A", "AAAA", "CNAME", "NS", "MX", "TXT", "CAA"]
    apex = dict(zip(names, await asyncio.gather(*[lookup(domain, name) for name in names])))
    www_a, www_c, dmarc = await asyncio.gather(lookup("www." + domain, "A"), lookup("www." + domain, "CNAME"), lookup("_dmarc." + domain, "TXT"))
    records = {name: values(apex[name], name) for name in names}
    problems = []
    if apex["A"]["status"] == 3:
        problems.append(issue("error", "nxdomain", "This domain does not exist in DNS (NXDOMAIN). It is not registered or its name servers are wrong."))
    elif not records["A"] and not records["AAAA"] and not records["CNAME"]:
        problems.append(issue("warn", "no_address", "The domain has no A, AAAA or CNAME record, so a browser has nowhere to go."))
    if records["CNAME"] and (records["MX"] or records["TXT"] or records["NS"]):
        problems.append(issue("error", "apex_cname", "A CNAME at the root cannot sit next to MX or TXT records. Use A records or your DNS provider's ALIAS or flattening."))
    www = values(www_a, "A") + values(www_c, "CNAME")
    if not www:
        problems.append(issue("warn", "no_www", "www." + domain + " has no record. People who type www will see an error."))
    problems += spf_problems(records["TXT"], bool(records["MX"]))
    problems += dmarc_problems(values(dmarc, "TXT"))
    if not records["CAA"]:
        problems.append(issue("info", "no_caa", "No CAA record. Adding one limits which authorities may issue certificates for this domain."))
    for host, target in [(domain, records["CNAME"]), ("www." + domain, values(www_c, "CNAME"))]:
        for name in target[:1]:
            check = await lookup(name, "A")
            if check["status"] == 3 or (not check["answers"] and (await lookup(name, "AAAA"))["answers"] == []):
                problems.append(issue("error", "dangling", host + " points to " + name + ", which does not resolve. Someone could claim that name and serve content on your domain."))
    for server in records["NS"]:
        if not re.match(r"^[a-z0-9.-]+$", server.lower()):
            problems.append(issue("warn", "odd_ns", "Unusual name server: " + server))
    weights = {"error": 25, "warn": 8, "info": 2}
    score = max(0, 100 - sum(weights[item["level"]] for item in problems))
    return {"domain": domain, "records": records, "www": www, "provider": provider_from_ns(records["NS"]), "issues": problems, "score": score,
            "ttl": min([item["ttl"] for item in apex["A"]["answers"]] or [0])}


# ── record plans ──────────────────────────────────────────────────────────────

GITHUB_PAGES_IPS = ["185.199.108.153", "185.199.109.153", "185.199.110.153", "185.199.111.153"]


def public_ip(text):
    try:
        address = ipaddress.ip_address(str(text).strip())
    except ValueError:
        raise ValueError("The server address must be an IP such as 203.0.113.10.")
    if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved or address.is_multicast or address.is_unspecified:
        raise ValueError("That is a private IP address; the internet cannot reach it.")
    return str(address)


def plan_records(domain, provider, hosts=None, target=""):
    """Exact records to add. Provider values change over time, so notes tell the person to confirm them in the provider's dashboard."""
    domain = normalize_domain(domain)
    provider = str(provider or "").strip().lower().replace(" ", "-")
    hosts = hosts or ["@", "www"]
    if not isinstance(hosts, list) or len(hosts) > 12:
        raise ValueError("Give up to 12 host names, for example [\"@\", \"www\", \"app\"].")
    target = str(target or "").strip().lower().rstrip(".")
    records = []
    notes = ["Use TTL 300 while you set this up, raise it to 3600 or more once everything works.",
             "Delete any older A, AAAA or CNAME record at the same name first; a name cannot be both a CNAME and an A record.",
             "Certificates are issued by the host only after DNS points at it, so HTTPS can take a few minutes to appear."]
    for host in hosts:
        name = fqdn(host, domain)
        apex = name == domain
        if provider == "vercel":
            records.append({"name": name, "type": "A", "value": "76.76.21.21"} if apex else {"name": name, "type": "CNAME", "value": "cname.vercel-dns.com"})
        elif provider == "netlify":
            if not apex and not target.endswith(".netlify.app"):
                raise ValueError("For Netlify give target as your site's address, such as my-site.netlify.app.")
            records.append({"name": name, "type": "A", "value": "75.2.60.5"} if apex else {"name": name, "type": "CNAME", "value": target})
        elif provider in ("github-pages", "github"):
            if apex:
                records += [{"name": name, "type": "A", "value": ip} for ip in GITHUB_PAGES_IPS]
            else:
                if not target.endswith(".github.io"):
                    raise ValueError("For GitHub Pages give target as your-user.github.io.")
                records.append({"name": name, "type": "CNAME", "value": target})
        elif provider in ("cloudflare-pages", "cloudflare"):
            if not target.endswith(".pages.dev"):
                raise ValueError("For Cloudflare Pages give target as your-project.pages.dev.")
            records.append({"name": name, "type": "CNAME", "value": target})
            if apex:
                notes.append("A root-domain CNAME only works if the domain's DNS is hosted at Cloudflare (it is flattened there).")
        elif provider in ("server", "vps", "own-server"):
            records.append({"name": name, "type": "A", "value": public_ip(target)})
        elif provider == "custom":
            if apex:
                raise ValueError("A CNAME cannot be placed at the root. Use provider server with an IP, or a host that gives you one.")
            if not re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", target):
                raise ValueError("Give target as a host name such as app.example-host.com.")
            records.append({"name": name, "type": "CNAME", "value": target})
        else:
            raise ValueError("Provider must be one of: vercel, netlify, github-pages, cloudflare-pages, server, custom.")
    for item in records:
        item["ttl"] = 300
    if provider in ("vercel", "netlify", "github-pages", "github"):
        notes.append("These provider values were correct at the time of writing. Confirm them in the provider's domain screen before saving.")
    return {"domain": domain, "provider": provider, "records": records, "notes": notes}


def same_value(kind, found, wanted):
    if kind in ("CNAME", "NS"):
        return found.rstrip(".").lower() == wanted.rstrip(".").lower()
    if kind == "AAAA":
        try:
            return ipaddress.ip_address(found) == ipaddress.ip_address(wanted)
        except ValueError:
            return False
    return found.strip() == wanted.strip()


async def check_records(records):
    """Do the expected records exist on two independent resolvers? Reports ok, missing, wrong, split (resolvers disagree) or conflict."""
    out = []
    wanted_by = {}
    for item in records[:40]:
        wanted_by.setdefault((item["name"].lower(), item["type"].upper()), []).append(str(item["value"]))
    for (name, kind), wanted in wanted_by.items():
        per = []
        for resolver in range(len(RESOLVERS)):
            answer = await lookup(name, kind, resolver)
            per.append(values(answer, kind))
        states = []
        for found in per:
            if all(any(same_value(kind, value, want) for value in found) for want in wanted):
                states.append("ok")
            elif found:
                states.append("wrong")
            else:
                states.append("missing")
        state = states[0] if states[0] == states[1] else "split"
        conflict = ""
        if kind == "CNAME" and state != "ok":
            other = await lookup(name, "A")
            if values(other, "A"):
                conflict = "An A record already exists at this name and blocks the CNAME."
        out.append({"name": name, "type": kind, "wanted": wanted, "found": per[0] or per[1], "state": state, "note": conflict})
    return {"all_ok": all(item["state"] == "ok" for item in out) and bool(out), "records": out}


# ── Cloudflare (user's own token) ─────────────────────────────────────────────

CF = "https://api.cloudflare.com/client/v4"


def cloudflare_row(user_id, wanted=""):
    rows = db.all_rows("SELECT * FROM connections WHERE user_id = ? AND provider = 'cloudflare' ORDER BY created_at", (user_id,))
    for row in rows:
        if wanted and wanted.lower() in (row["id"].lower(), (row["label"] or "").lower(), row["account"].lower()):
            return row
    return rows[0] if rows else None


async def cf_call(token, method, path, params=None, data=None):
    async with httpx.AsyncClient(timeout=20, headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "User-Agent": AGENT}) as client:
        reply = await client.request(method, CF + path, params=params, json=data)
    try:
        body = reply.json()
    except ValueError:
        raise ValueError("Cloudflare answered with something unexpected (" + str(reply.status_code) + ").")
    if not body.get("success"):
        errors = "; ".join(str(item.get("message")) for item in body.get("errors") or [])[:300]
        if reply.status_code in (401, 403):
            raise ValueError("Cloudflare rejected the saved token (" + errors + "). Create a token with Zone: DNS: Edit for this zone and save it again in Settings > Connections.")
        raise ValueError("Cloudflare error " + str(reply.status_code) + ": " + errors)
    return body


async def cf_verify_token(token):
    body = await cf_call(token, "GET", "/user/tokens/verify")
    return body.get("result", {}).get("status") == "active"


async def cf_zone(token, domain):
    for name in zone_candidates(domain):
        body = await cf_call(token, "GET", "/zones", params={"name": name})
        if body.get("result"):
            return body["result"][0]
    raise ValueError("None of your Cloudflare zones covers " + domain + ". Add the domain to Cloudflare first, or use the records plan and add them at your DNS provider.")


async def apply_records(user_id, domain, records, confirm=False, connection=""):
    """Dry run unless confirm is true. Creates or updates A, AAAA, CNAME and TXT records. Never deletes; conflicts are reported for the owner to resolve."""
    row = cloudflare_row(user_id, connection)
    if row is None:
        raise ValueError("No Cloudflare account is linked. The owner can add a DNS-edit API token in Settings > Connections, or add the records by hand from the plan.")
    token = vault.unseal(row["token_enc"])
    domain = normalize_domain(domain)
    zone = await cf_zone(token, domain)
    plan = []
    for item in records[:40]:
        kind = str(item.get("type") or "").upper()
        if kind not in ("A", "AAAA", "CNAME", "TXT"):
            raise ValueError("Only A, AAAA, CNAME and TXT records can be added.")
        name = fqdn(item.get("name"), domain)
        if not (name == zone["name"] or name.endswith("." + zone["name"])):
            raise ValueError(name + " is outside the zone " + zone["name"] + ".")
        value = str(item.get("value") or "").strip()
        if not value:
            raise ValueError("Record " + name + " has no value.")
        existing = (await cf_call(token, "GET", "/zones/" + zone["id"] + "/dns_records", params={"name": name, "per_page": 50}))["result"]
        same_type = [entry for entry in existing if entry["type"] == kind]
        clash = [entry for entry in existing if entry["type"] != kind and (kind == "CNAME" or entry["type"] in ("CNAME", "A", "AAAA") and kind in ("A", "AAAA", "CNAME"))]
        step = {"name": name, "type": kind, "value": value, "action": "create", "note": ""}
        if any(same_value(kind, entry["content"], value) for entry in same_type):
            step["action"] = "keep"
        elif clash:
            step["action"] = "conflict"
            step["note"] = "A " + clash[0]["type"] + " record already exists here (" + clash[0]["content"][:60] + "). Remove it in Cloudflare if you want this one."
        elif same_type and kind == "CNAME":
            step["action"] = "update"
            step["id"] = same_type[0]["id"]
        plan.append(step)
    if not confirm:
        return {"applied": False, "zone": zone["name"], "plan": plan, "message": "Dry run. Nothing was changed. Run again with confirm to apply the create and update steps."}
    done = []
    for step in plan:
        if step["action"] not in ("create", "update"):
            done.append(step)
            continue
        body = {"type": step["type"], "name": step["name"], "content": step["value"], "ttl": 300 if step["type"] != "TXT" else 1, "proxied": False}
        if step["action"] == "update":
            await cf_call(token, "PUT", "/zones/" + zone["id"] + "/dns_records/" + step["id"], data=body)
        else:
            await cf_call(token, "POST", "/zones/" + zone["id"] + "/dns_records", data=body)
        step["action"] = "done-" + step["action"]
        done.append(step)
    db.update("connections", "id", row["id"], {"last_used": db.now()})
    return {"applied": True, "zone": zone["name"], "plan": done, "message": "Applied. Run check to see when every resolver agrees."}


# ── live check ────────────────────────────────────────────────────────────────

SECURITY_HEADERS = [
    ("strict-transport-security", "warn", "No HSTS header: browsers may still try plain HTTP first. Add Strict-Transport-Security: max-age=31536000; includeSubDomains."),
    ("content-security-policy", "info", "No Content-Security-Policy. It is the strongest protection against injected scripts; start with report-only."),
    ("x-content-type-options", "warn", "Missing X-Content-Type-Options: nosniff."),
    ("referrer-policy", "info", "Missing Referrer-Policy (strict-origin-when-cross-origin is a good default)."),
    ("permissions-policy", "info", "Missing Permissions-Policy: camera, microphone and location are not explicitly turned off."),
]


def analyze_headers(headers, is_html=True):
    low = {key.lower(): value for key, value in headers.items()}
    out = []
    for name, level, text in SECURITY_HEADERS:
        if name not in low:
            out.append(issue(level, "header_" + name, text))
    framing = "x-frame-options" in low or "frame-ancestors" in low.get("content-security-policy", "")
    if is_html and not framing:
        out.append(issue("warn", "header_framing", "Nothing stops other sites from putting this page in a frame (clickjacking). Add X-Frame-Options: DENY or CSP frame-ancestors 'none'."))
    if "server" in low and re.search(r"\d+\.\d+", low["server"]):
        out.append(issue("info", "header_server", "The Server header shows a version number (" + low["server"][:40] + "); hide it."))
    if "x-powered-by" in low:
        out.append(issue("info", "header_powered", "X-Powered-By reveals your stack (" + low["x-powered-by"][:40] + ")."))
    cache = low.get("cache-control", "")
    if is_html and "no-store" not in cache and "max-age" in cache:
        age = re.search(r"max-age=(\d+)", cache)
        if age and int(age.group(1)) > 86400:
            out.append(issue("warn", "html_cache", "The page itself is cached for more than a day, so updates will take that long to appear. Cache only fingerprinted assets for long."))
    if is_html and "content-encoding" not in low:
        out.append(issue("warn", "no_compression", "The page is not compressed (gzip, br or zstd). That is slower for every visitor."))
    return out


async def host_is_public(host):
    return await asyncio.to_thread(web.public_host, host)


async def cert_info(host):
    if not await host_is_public(host):
        raise ValueError("That host resolves to a private address and will not be contacted.")
    context = ssl.create_default_context()
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, 443, ssl=context, server_hostname=host), 8)
    except ssl.SSLCertVerificationError as problem:
        return {"ok": False, "error": "The certificate is not trusted: " + str(problem.verify_message or problem)[:160]}
    except (OSError, asyncio.TimeoutError) as problem:
        return {"ok": False, "error": "Could not open HTTPS on port 443 (" + type(problem).__name__ + ")."}
    try:
        cert = writer.get_extra_info("peercert") or {}
    finally:
        writer.close()
    ends = ssl.cert_time_to_seconds(cert["notAfter"]) if cert.get("notAfter") else 0
    issuer = ""
    for part in cert.get("issuer", ()):
        for key, value in part:
            if key == "organizationName":
                issuer = value
    days = int((ends - time.time()) // 86400) if ends else 0
    return {"ok": True, "days_left": days, "issuer": issuer, "expires": int(ends)}


async def fetch_chain(url, limit=6):
    """Follow redirects by hand so every hop is checked against private addresses."""
    chain = []
    current = url
    async with httpx.AsyncClient(timeout=15, follow_redirects=False, headers={"User-Agent": AGENT, "Accept-Encoding": "gzip, br"}) as client:
        for _ in range(limit):
            parts = urlparse(current)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise ValueError("Only http and https addresses can be checked.")
            if not await host_is_public(parts.hostname):
                raise ValueError("That address is private and will not be contacted.")
            started = time.time()
            reply = await client.get(current)
            chain.append({"url": current, "status": reply.status_code, "headers": dict(reply.headers), "ms": int((time.time() - started) * 1000), "body": reply.text[:200000] if reply.status_code < 300 else ""})
            location = reply.headers.get("location")
            if reply.status_code in (301, 302, 303, 307, 308) and location:
                current = str(httpx.URL(current).join(location))
                continue
            return chain
    chain[-1]["too_many"] = True
    return chain


def html_basics(body):
    problems = []
    title = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    if not title or not title.group(1).strip():
        problems.append(issue("warn", "no_title", "The page has no <title>."))
    if not re.search(r"<meta[^>]+name=[\"']?description[\"']?", body, re.I):
        problems.append(issue("warn", "no_description", "No meta description: search results will show random text."))
    if not re.search(r"<meta[^>]+name=[\"']?viewport[\"']?", body, re.I):
        problems.append(issue("warn", "no_viewport", "No viewport meta tag: the page will look tiny on phones."))
    if not re.search(r"<html[^>]+lang=", body, re.I):
        problems.append(issue("info", "no_lang", "The <html> tag has no lang attribute."))
    return problems


async def live_check(target):
    text = str(target or "").strip()
    domain = normalize_domain(text)
    problems = []
    http_chain = await fetch_chain("http://" + domain + "/")
    first = http_chain[0]
    if first["status"] not in (301, 302, 307, 308) or not str(http_chain[-1]["url"]).startswith("https://"):
        problems.append(issue("error", "no_https_redirect", "http://" + domain + " does not send visitors to https://."))
    chain = await fetch_chain("https://" + domain + "/")
    last = chain[-1]
    final_host = urlparse(last["url"]).hostname or domain
    if last["status"] >= 500:
        problems.append(issue("error", "server_error", "The site answers with an error (" + str(last["status"]) + ")."))
    elif last["status"] >= 400:
        problems.append(issue("error", "client_error", "The home page answers " + str(last["status"]) + "."))
    if chain[-1].get("too_many"):
        problems.append(issue("error", "redirect_loop", "Too many redirects: the address bounces around without settling."))
    cert = await cert_info(final_host)
    if not cert["ok"]:
        problems.append(issue("error", "certificate", cert["error"]))
    elif cert["days_left"] < 0:
        problems.append(issue("error", "cert_expired", "The certificate has expired."))
    elif cert["days_left"] < 14:
        problems.append(issue("warn", "cert_soon", "The certificate expires in " + str(cert["days_left"]) + " days. Check that automatic renewal works."))
    is_html = "text/html" in last["headers"].get("content-type", "").lower()
    problems += analyze_headers(last["headers"], is_html)
    if is_html:
        problems += html_basics(last["body"])
    if last["ms"] > 2000:
        problems.append(issue("warn", "slow", "The home page took " + str(last["ms"]) + " ms to answer. Under 800 ms feels instant."))
    other = "www." + domain if not domain.startswith("www.") else domain[4:]
    try:
        alt = await fetch_chain("https://" + other + "/", 4)
        alt_host = urlparse(alt[-1]["url"]).hostname
        if alt_host != final_host:
            problems.append(issue("warn", "two_sites", other + " and " + domain + " both answer but end on different hosts (" + str(alt_host) + " vs " + final_host + "). Pick one and redirect the other, or search engines see duplicates."))
    except (ValueError, httpx.HTTPError):
        problems.append(issue("info", "alt_host", other + " does not answer over HTTPS."))
    weights = {"error": 25, "warn": 8, "info": 2}
    return {"domain": domain, "final_url": last["url"], "status": last["status"], "ms": last["ms"], "redirects": [{"url": item["url"], "status": item["status"]} for item in chain],
            "certificate": cert, "issues": problems, "score": max(0, 100 - sum(weights[item["level"]] for item in problems))}


# ── header files for any host ─────────────────────────────────────────────────

HEADER_SET = [
    ("Strict-Transport-Security", "max-age=31536000; includeSubDomains"),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"),
    ("Content-Security-Policy-Report-Only", "default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"),
]


def header_files(target):
    target = str(target or "").lower()
    if target in ("netlify", "cloudflare", "cloudflare-pages"):
        lines = ["/*"] + ["  " + key + ": " + value for key, value in HEADER_SET] + ["", "/assets/*", "  Cache-Control: public, max-age=31536000, immutable"]
        return {"public/_headers": "\n".join(lines) + "\n"}
    if target == "vercel":
        rules = [{"source": "/(.*)", "headers": [{"key": key, "value": value} for key, value in HEADER_SET]},
                 {"source": "/assets/(.*)", "headers": [{"key": "Cache-Control", "value": "public, max-age=31536000, immutable"}]}]
        return {"vercel.headers.json": json.dumps({"headers": rules}, indent=2) + "\n"}
    if target == "nginx":
        lines = ['add_header ' + key + ' "' + value.replace('"', '\\"') + '" always;' for key, value in HEADER_SET]
        lines += ["server_tokens off;", "gzip on;", "gzip_types text/css application/javascript application/json image/svg+xml;"]
        return {"security-headers.conf": "\n".join(lines) + "\n"}
    if target == "caddy":
        lines = ["header {"] + ['    ' + key + ' "' + value + '"' for key, value in HEADER_SET] + ["    -Server", "}", "encode zstd gzip"]
        return {"security-headers.caddy": "\n".join(lines) + "\n"}
    raise ValueError("Target must be one of: netlify, cloudflare-pages, vercel, nginx, caddy.")


# ── site audit ────────────────────────────────────────────────────────────────

SKIP_DIRS = {"node_modules", ".git", ".cache", "__pycache__"}


def find_build(root):
    root = Path(root)
    for name in ("dist", "build", "out", ".output/public", "public", "_site", "site"):
        folder = root / name
        if (folder / "index.html").is_file():
            return folder
    return root


def page_problems(rel, text):
    out = []

    def add(level, code, message):
        out.append({"page": rel, **issue(level, code, message)})
    title = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    size = len(re.sub(r"\s+", " ", title.group(1)).strip()) if title else 0
    if size == 0:
        add("error", "no_title", "No <title>.")
    elif size > 70:
        add("info", "long_title", "Title is " + str(size) + " characters; search results cut it near 60.")
    description = re.search(r"<meta[^>]+name=[\"']?description[\"']?[^>]*content=[\"']([^\"']*)", text, re.I)
    if not description:
        add("warn", "no_description", "No meta description.")
    elif not 50 <= len(description.group(1)) <= 170:
        add("info", "description_length", "Meta description is " + str(len(description.group(1))) + " characters; 50 to 160 reads best.")
    if not re.search(r"<meta[^>]+name=[\"']viewport", text, re.I):
        add("error", "no_viewport", "No viewport meta tag, so phones show a zoomed-out desktop page.")
    if not re.search(r"<html[^>]+lang=", text, re.I):
        add("warn", "no_lang", "<html> has no lang attribute (screen readers and translation need it).")
    if not re.search(r"<link[^>]+rel=[\"']canonical", text, re.I):
        add("info", "no_canonical", "No canonical link.")
    if not re.search(r"property=[\"']og:title", text, re.I) or not re.search(r"property=[\"']og:image", text, re.I):
        add("warn", "no_og", "Missing Open Graph title or image: shared links will look bare.")
    if not re.search(r"<link[^>]+rel=[\"'](shortcut )?icon", text, re.I):
        add("info", "no_icon_link", "No favicon link.")
    heads = len(re.findall(r"<h1[\s>]", text, re.I))
    if heads == 0 and len(text) > 800 and "id=\"root\"" not in text:
        add("warn", "no_h1", "No <h1> heading.")
    elif heads > 1:
        add("info", "many_h1", str(heads) + " <h1> headings; one per page is clearer.")
    missing_alt = [tag for tag in re.findall(r"<img\b[^>]*>", text, re.I) if not re.search(r"\balt=", tag, re.I)]
    if missing_alt:
        add("warn", "img_alt", str(len(missing_alt)) + " image(s) without alt text.")
    mixed = re.findall(r"""(?:src|href|action)=["'](http://(?!www\.w3\.org)[^"']+)""", text, re.I)
    mixed = [item for item in mixed if not re.search(r"<a\b[^>]*href=[\"']" + re.escape(item), text, re.I)]
    if mixed:
        add("error", "mixed_content", "Plain http:// resources (" + mixed[0][:60] + "): browsers block or warn on them over HTTPS.")
    unsafe = [tag for tag in re.findall(r"<a\b[^>]*target=[\"']_blank[\"'][^>]*>", text, re.I) if "noopener" not in tag.lower() and "noreferrer" not in tag.lower()]
    if unsafe:
        add("info", "noopener", str(len(unsafe)) + " link(s) open a new tab without rel=\"noopener\".")
    if re.search(r"<script[^>]+src=[\"'][^\"']+[\"'](?![^>]*(async|defer|type=[\"']module))", text, re.I) and "</body>" in text:
        add("info", "blocking_script", "A script loads without async, defer or type=module and can delay the first paint.")
    if re.search(r"(lorem ipsum|your text here|coming soon|todo:|placeholder text)", text, re.I):
        add("warn", "placeholder", "Placeholder text is still on the page.")
    return out


def audit(root):
    root = Path(root)
    base = find_build(root)
    pages, extra = [], []
    big = []
    count = 0
    for path in sorted(base.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts) or not path.is_file():
            continue
        count += 1
        if count > 3000:
            break
        rel = str(path.relative_to(base))
        size = path.stat().st_size
        low = rel.lower()
        if low.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif")) and size > 400_000:
            big.append((rel, size))
        if low.endswith(".js") and size > 900_000:
            extra.append({"page": rel, **issue("warn", "heavy_js", "This script is " + str(size // 1024) + " KB. Split it or load it only where needed.")})
        if low.endswith(".mp4") and size > 15_000_000:
            extra.append({"page": rel, **issue("warn", "heavy_video", "A video of " + str(size // 1_000_000) + " MB will be slow on phones. Compress it or stream it.")})
        if low.endswith((".html", ".htm")) and len(pages) < 200:
            pages.append((rel, path.read_text("utf-8", "ignore")[:400000]))
    problems = []
    if not (base / "index.html").is_file():
        problems.append({"page": "", **issue("error", "no_index", "There is no index.html in the build folder (" + str(base.relative_to(root) if base != root else ".") + "). Run the build first.")})
    for rel, text in pages:
        problems += page_problems(rel, text)
    for rel, size in big[:8]:
        problems.append({"page": rel, **issue("warn", "heavy_image", "This image is " + str(size // 1024) + " KB. Resize and compress it (WebP or AVIF).")})
    problems += extra
    names = {str(p.relative_to(base)).lower() for p in base.rglob("*") if p.is_file() and not any(part in SKIP_DIRS for part in p.parts)} if count <= 3000 else set()
    if count <= 3000:
        if "robots.txt" not in names:
            problems.append({"page": "", **issue("warn", "no_robots", "No robots.txt.")})
        if "sitemap.xml" not in names and not any(name.startswith("sitemap") for name in names):
            problems.append({"page": "", **issue("warn", "no_sitemap", "No sitemap.xml: search engines find pages more slowly.")})
        if "404.html" not in names and "404/index.html" not in names:
            problems.append({"page": "", **issue("info", "no_404", "No 404 page: visitors who mistype see the host's default error.")})
        if "favicon.ico" not in names and not any(name.startswith("favicon") for name in names):
            problems.append({"page": "", **issue("info", "no_favicon", "No favicon file.")})
    weights = {"error": 15, "warn": 5, "info": 1}
    penalty = sum(weights[item["level"]] for item in problems)
    return {"folder": str(base.relative_to(root)) if base != root else ".", "pages": len(pages), "issues": problems[:80], "total_issues": len(problems), "score": max(0, 100 - penalty),
            "ready": not any(item["level"] == "error" for item in problems)}


# ── backend server bundle ─────────────────────────────────────────────────────

NAME_OK = re.compile(r"^[a-z][a-z0-9-]{1,38}$")
DEFAULT_START = {"node": "node server.js", "python": "uvicorn app.main:app --host 0.0.0.0 --port 8000"}


def bundle(kind, name, domain, port=3000, start="", database="", repo_path="."):
    kind = str(kind or "").lower()
    if kind not in ("node", "python", "static"):
        raise ValueError("kind must be node, python or static.")
    if not NAME_OK.match(str(name or "")):
        raise ValueError("name must be lowercase letters, digits and dashes, starting with a letter (for example my-shop).")
    domain = normalize_domain(domain)
    try:
        port = int(port)
    except (TypeError, ValueError):
        raise ValueError("port must be a number.")
    if not 1024 <= port <= 65535:
        raise ValueError("port must be between 1024 and 65535.")
    database = str(database or "").lower()
    if database not in ("", "sqlite", "postgres"):
        raise ValueError("database must be empty, sqlite or postgres.")
    start = str(start or DEFAULT_START.get(kind, "")).strip()
    if "\n" in start or "\r" in start or len(start) > 200:
        raise ValueError("start must be one short command.")
    args = json.dumps(shlex.split(start)) if kind != "static" else "[]"
    www = "www." + domain
    health = "/health"
    files = {}
    if kind == "node":
        files["Dockerfile"] = (
            "FROM node:22-alpine AS deps\nWORKDIR /app\nCOPY package*.json ./\nRUN npm ci --omit=dev\n\n"
            "FROM node:22-alpine\nENV NODE_ENV=production\nWORKDIR /app\nCOPY --from=deps /app/node_modules ./node_modules\nCOPY . .\n"
            "RUN addgroup -S app && adduser -S app -G app && chown -R app:app /app\nUSER app\nEXPOSE " + str(port) + "\n"
            "HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD wget -qO- http://127.0.0.1:" + str(port) + health + " || exit 1\nCMD " + args + "\n")
    elif kind == "python":
        files["Dockerfile"] = (
            "FROM python:3.12-slim\nENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1\nWORKDIR /app\nCOPY requirements.txt ./\nRUN pip install -r requirements.txt\nCOPY . .\n"
            "RUN useradd -r -u 10001 app && chown -R app /app\nUSER app\nEXPOSE " + str(port) + "\n"
            "HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c \"import urllib.request,sys;urllib.request.urlopen('http://127.0.0.1:" + str(port) + health + "',timeout=4)\" || exit 1\nCMD " + args + "\n")
    compose = ["services:"]
    if kind != "static":
        compose += ["  app:", "    build: " + repo_path, "    restart: unless-stopped", "    env_file: .env", "    environment:", "      PORT: \"" + str(port) + "\"",
                    "    expose:", "      - \"" + str(port) + "\"", "    volumes:", "      - appdata:/data"]
        if database == "postgres":
            compose += ["    depends_on:", "      db:", "        condition: service_healthy"]
    compose += ["  caddy:", "    image: caddy:2", "    restart: unless-stopped", "    ports:", "      - \"80:80\"", "      - \"443:443\"", "      - \"443:443/udp\"", "    volumes:",
                "      - ./Caddyfile:/etc/caddy/Caddyfile:ro", "      - caddy_data:/data", "      - caddy_config:/config"]
    if kind == "static":
        compose += ["      - ./site:/srv:ro"]
    else:
        compose += ["    depends_on:", "      - app"]
    if database == "postgres":
        compose += ["  db:", "    image: postgres:16-alpine", "    restart: unless-stopped", "    env_file: .env", "    environment:", "      POSTGRES_DB: " + name.replace("-", "_"),
                    "      POSTGRES_USER: " + name.replace("-", "_"), "    volumes:", "      - pgdata:/var/lib/postgresql/data", "    healthcheck:",
                    "      test: [\"CMD-SHELL\", \"pg_isready -U " + name.replace("-", "_") + "\"]", "      interval: 10s", "      timeout: 5s", "      retries: 5"]
    compose += ["volumes:", "  caddy_data:", "  caddy_config:"] + (["  appdata:"] if kind != "static" else []) + (["  pgdata:"] if database == "postgres" else [])
    files["docker-compose.yml"] = "\n".join(compose) + "\n"
    body = "    root * /srv\n    try_files {path} /index.html\n    file_server\n" if kind == "static" else "    reverse_proxy app:" + str(port) + "\n"
    headers = "\n".join("        " + key + " \"" + value + "\"" for key, value in HEADER_SET)
    files["Caddyfile"] = (www + " {\n    redir https://" + domain + "{uri} permanent\n}\n\n" + domain + " {\n    encode zstd gzip\n    header {\n" + headers + "\n        -Server\n    }\n" + body + "}\n")
    env = ["# Copy to .env on the server and fill in. Never commit the real .env.", "NODE_ENV=production" if kind == "node" else "APP_ENV=production", "PORT=" + str(port)]
    if database == "postgres":
        env += ["POSTGRES_PASSWORD=change-me-to-a-long-random-value", "DATABASE_URL=postgresql://" + name.replace("-", "_") + ":change-me-to-a-long-random-value@db:5432/" + name.replace("-", "_")]
    elif database == "sqlite":
        env += ["DATABASE_PATH=/data/app.db"]
    env += ["SECRET_KEY=generate-with-openssl-rand-hex-32"]
    files[".env.example"] = "\n".join(env) + "\n"
    files["deploy.sh"] = (
        "#!/usr/bin/env bash\n# Run on a fresh Ubuntu or Debian server as root or with sudo. Safe to run again.\nset -euo pipefail\ncd \"$(dirname \"$0\")\"\n"
        "[ -f .env ] || { echo \"Create .env first (copy .env.example and fill it in).\"; exit 1; }\n"
        "if ! command -v docker >/dev/null 2>&1; then curl -fsSL https://get.docker.com | sh; fi\n"
        "if command -v ufw >/dev/null 2>&1; then ufw allow 22/tcp; ufw allow 80/tcp; ufw allow 443/tcp; ufw allow 443/udp; ufw --force enable; fi\n"
        "docker compose pull --ignore-buildable 2>/dev/null || true\ndocker compose up -d --build\n"
        "echo \"Waiting for https://" + domain + " ...\"\n"
        "for i in $(seq 1 30); do\n  if curl -fsS -o /dev/null https://" + domain + (health if kind != "static" else "/") + "; then echo \"Live and healthy.\"; exit 0; fi\n  sleep 5\ndone\n"
        "echo \"Not healthy yet. Check DNS points to this server, then: docker compose logs --tail=100\"; exit 1\n")
    if kind != "static":
        dump = ("docker compose exec -T db pg_dump -U " + name.replace("-", "_") + " " + name.replace("-", "_") + " | gzip > \"$DEST/db-$STAMP.sql.gz\"\n" if database == "postgres"
                else "docker compose cp app:/data \"$DEST/data-$STAMP\" 2>/dev/null || true\ntar -czf \"$DEST/data-$STAMP.tgz\" -C \"$DEST\" \"data-$STAMP\" && rm -rf \"$DEST/data-$STAMP\"\n")
        files["backup.sh"] = ("#!/usr/bin/env bash\n# Daily backup, keeps 14 copies. Copy the folder off the server too (rclone, scp) and test a restore once.\nset -euo pipefail\ncd \"$(dirname \"$0\")\"\n"
                              "DEST=\"${BACKUP_DIR:-./backups}\"; STAMP=$(date +%Y%m%d-%H%M)\nmkdir -p \"$DEST\"\n" + dump + "ls -1t \"$DEST\" | tail -n +15 | while read -r f; do rm -rf \"$DEST/$f\"; done\n")
    files[".github/workflows/deploy.yml"] = (
        "name: deploy\non:\n  push:\n    branches: [main]\njobs:\n  deploy:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n"
        "      - name: Prepare SSH\n        run: |\n          install -m 700 -d ~/.ssh\n          echo \"${{ secrets.DEPLOY_KEY }}\" > ~/.ssh/id_ed25519\n          chmod 600 ~/.ssh/id_ed25519\n"
        "          echo \"${{ secrets.DEPLOY_KNOWN_HOSTS }}\" > ~/.ssh/known_hosts\n"
        "      - name: Copy and start\n        run: |\n          rsync -az --delete --exclude .git --exclude .env --exclude backups ./ ${{ secrets.DEPLOY_USER }}@${{ secrets.DEPLOY_HOST }}:/opt/" + name + "/\n"
        "          ssh ${{ secrets.DEPLOY_USER }}@${{ secrets.DEPLOY_HOST }} 'cd /opt/" + name + " && bash deploy.sh'\n")
    files["DEPLOY.md"] = (
        "# Deploy " + name + " to " + domain + "\n\n1. Point DNS: an A record for `" + domain + "` and `www` to your server's IP (Forkwise Ship can plan and check it).\n"
        "2. On the server: `sudo mkdir -p /opt/" + name + " && sudo chown $USER /opt/" + name + "`, copy this project there, `cp .env.example .env` and fill it in.\n"
        "3. `bash deploy.sh`. Caddy gets and renews the HTTPS certificate by itself.\n"
        "4. Optional CI: add repository secrets DEPLOY_KEY (a deploy-only SSH private key), DEPLOY_HOST, DEPLOY_USER, DEPLOY_KNOWN_HOSTS. Never put them in files.\n"
        "5. Backups: `crontab -e` and add `15 3 * * * cd /opt/" + name + " && bash backup.sh`. Copy backups off the server and test one restore.\n\n"
        "Roll back: `git checkout <previous commit> && bash deploy.sh` (or re-run the previous workflow run).\n"
        "Your app must answer `GET " + health + "` with 200 when it and its database work.\n")
    return {"files": files, "domain": domain, "notes": ["Nothing here contains a password or key. Secrets live in .env on the server and in repository secrets.",
                                                         "Forkwise does not log in to your server. You copy the bundle and run deploy.sh yourself, then run the live check."]}
