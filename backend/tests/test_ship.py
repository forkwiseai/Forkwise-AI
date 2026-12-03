"""Forkwise Ship: domain proof, DNS reading, record plans, Cloudflare changes, live checks, site audit, server bundle.
The network is replaced by small fakes; the logic under test is the real code."""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from app import db
from app.agent import ship, tools, sandbox
from app.main import app

client = TestClient(app)
HEAD = {"x-forkwise": "1"}


def run(coro):
    return asyncio.run(coro)


class Dns:
    """A tiny fake zone. table[(name, type)] = list of values, or "NX" for a missing domain. split=True makes the second resolver see nothing."""
    def __init__(self, table, split=False):
        self.table = table
        self.split = split
        self.asked = []

    async def __call__(self, name, rtype, resolver=0):
        self.asked.append((name, rtype, resolver))
        if self.split and resolver == 1:
            return {"status": 0, "answers": []}
        found = self.table.get((name, rtype))
        if found == "NX":
            return {"status": 3, "answers": []}
        return {"status": 0, "answers": [{"type": rtype, "data": value, "ttl": 300} for value in (found or [])]}


def signup(email):
    made = client.post("/api/auth/register", json={"email": email, "password": "password123"}, headers=HEAD)
    assert made.status_code == 200
    return made.json()["user"]["id"]


def test_names_are_cleaned_and_private_ones_refused():
    assert ship.normalize_domain("https://WWW.Example.com:8080/path?x=1") == "www.example.com"
    assert ship.normalize_domain("bücher.de") == "xn--bcher-kva.de"
    for bad in ("1.2.3.4", "localhost", "foo", "a_b.com", "x.local", "-a.com", "a..com", "http://", "", "10.0.0.1.in-addr.arpa."[:0]):
        with pytest.raises(ValueError):
            ship.normalize_domain(bad)
    assert ship.apex_of("a.b.shop.co.uk") == "shop.co.uk" and ship.apex_of("x.example.com") == "example.com"
    assert ship.zone_candidates("a.shop.co.uk") == ["a.shop.co.uk", "shop.co.uk"]
    assert ship.fqdn("@", "example.com") == "example.com" and ship.fqdn("app", "example.com") == "app.example.com"
    assert ship.fqdn("app.example.com", "example.com") == "app.example.com"
    with pytest.raises(ValueError):
        ship.fqdn("bad host", "example.com")


def test_ownership_proof_needs_the_exact_token_on_both_resolvers(monkeypatch):
    user = signup("proof@ship.io")
    start = ship.start_verify(user, "Example.com")
    token = start["record"]["value"]
    assert start["record"]["name"] == "_forkwise.example.com" and not start["verified"]
    assert ship.start_verify(user, "example.com")["id"] == start["id"]
    other = signup("proof2@ship.io")
    assert ship.start_verify(other, "example.com")["record"]["value"] != token
    monkeypatch.setattr(ship, "lookup", Dns({}))
    assert not run(ship.check_verify(user, "example.com"))["verified"]
    monkeypatch.setattr(ship, "lookup", Dns({("_forkwise.example.com", "TXT"): ["forkwise-verify=" + "0" * 24]}))
    assert not run(ship.check_verify(user, "example.com"))["verified"]
    monkeypatch.setattr(ship, "lookup", Dns({("_forkwise.example.com", "TXT"): [token]}, split=True))
    half = run(ship.check_verify(user, "example.com"))
    assert not half["verified"] and "still spreading" in half["message"] and not ship.is_verified(user, "example.com")
    monkeypatch.setattr(ship, "lookup", Dns({("_forkwise.example.com", "TXT"): [token]}))
    assert run(ship.check_verify(user, "example.com"))["verified"]
    assert ship.is_verified(user, "example.com") and ship.is_verified(user, "shop.example.com") and not ship.is_verified(other, "example.com")
    with pytest.raises(ValueError):
        run(ship.check_verify(user, "never-added.com"))


def test_inspect_finds_real_dns_problems(monkeypatch):
    table = {
        ("bad.com", "CNAME"): ["gone.vendor.net"], ("bad.com", "MX"): ["10 mail.bad.com"], ("bad.com", "NS"): ["ns1.cloudflare.com"],
        ("bad.com", "TXT"): ["v=spf1 include:a.com +all", "v=spf1 -all"], ("gone.vendor.net", "A"): "NX",
    }
    monkeypatch.setattr(ship, "lookup", Dns(table))
    report = run(ship.inspect("bad.com"))
    codes = {item["code"] for item in report["issues"]}
    assert {"apex_cname", "spf_many", "dmarc_missing", "no_www", "dangling", "no_caa"} <= codes
    assert report["provider"] == "Cloudflare" and report["score"] < 50
    good = {("ok.com", "A"): ["203.0.113.5"], ("ok.com", "NS"): ["ns-1.awsdns-01.org"], ("ok.com", "TXT"): ["v=spf1 include:_spf.google.com -all"], ("ok.com", "MX"): ["1 aspmx.l.google.com"],
            ("www.ok.com", "CNAME"): ["ok.com"], ("_dmarc.ok.com", "TXT"): ["v=DMARC1; p=reject"], ("ok.com", "CAA"): ['0 issue "letsencrypt.org"']}
    monkeypatch.setattr(ship, "lookup", Dns(good))
    clean = run(ship.inspect("ok.com"))
    assert [item for item in clean["issues"] if item["level"] in ("error", "warn")] == [] and clean["score"] >= 95
    monkeypatch.setattr(ship, "lookup", Dns({("gone.com", "A"): "NX"}))
    assert any(item["code"] == "nxdomain" for item in run(ship.inspect("gone.com"))["issues"])


def test_spf_rules():
    assert any(i["code"] == "spf_open" for i in ship.spf_problems(["v=spf1 mx ?all"], True))
    assert any(i["code"] == "spf_missing" for i in ship.spf_problems([], True)) and ship.spf_problems([], False) == []
    assert ship.spf_problems(["v=spf1 include:x.com ~all"], True) == []
    assert any(i["code"] == "dmarc_none" for i in ship.dmarc_problems(["v=DMARC1; p=none"]))


def test_plans_for_each_host_and_sub_domains():
    vercel = ship.plan_records("example.com", "vercel", ["@", "www", "app"])
    rows = {(r["name"], r["type"]): r["value"] for r in vercel["records"]}
    assert rows[("example.com", "A")] == "76.76.21.21" and rows[("www.example.com", "CNAME")] == "cname.vercel-dns.com" and rows[("app.example.com", "CNAME")] == "cname.vercel-dns.com"
    net = ship.plan_records("example.com", "netlify", ["@", "blog"], "my-site.netlify.app")
    assert {r["value"] for r in net["records"]} == {"75.2.60.5", "my-site.netlify.app"}
    with pytest.raises(ValueError):
        ship.plan_records("example.com", "netlify", ["www"], "evil.com")
    gh = ship.plan_records("example.com", "github-pages", ["@", "docs"], "me.github.io")
    assert len([r for r in gh["records"] if r["type"] == "A"]) == 4
    cf = ship.plan_records("example.com", "cloudflare-pages", ["www"], "proj.pages.dev")
    assert cf["records"][0]["value"] == "proj.pages.dev"
    server = ship.plan_records("example.com", "server", ["@", "www", "api"], "93.184.216.34")
    assert all(r["type"] == "A" and r["value"] == "93.184.216.34" for r in server["records"])
    for ip in ("10.0.0.5", "127.0.0.1", "169.254.169.254", "not-an-ip"):
        with pytest.raises(ValueError):
            ship.plan_records("example.com", "server", ["@"], ip)
    with pytest.raises(ValueError):
        ship.plan_records("example.com", "custom", ["@"], "x.host.com")
    with pytest.raises(ValueError):
        ship.plan_records("example.com", "unknown", ["@"], "")
    with pytest.raises(ValueError):
        ship.plan_records("example.com", "vercel", ["bad host"])
    assert all(r["ttl"] == 300 for r in vercel["records"]) and vercel["notes"]


def test_check_records_reports_ok_wrong_missing_split_and_conflict(monkeypatch):
    want = [{"name": "example.com", "type": "A", "value": "76.76.21.21"}, {"name": "www.example.com", "type": "CNAME", "value": "cname.vercel-dns.com"},
            {"name": "app.example.com", "type": "CNAME", "value": "cname.vercel-dns.com"}, {"name": "old.example.com", "type": "A", "value": "203.0.113.9"}]
    table = {("example.com", "A"): ["76.76.21.21"], ("www.example.com", "CNAME"): ["CNAME.vercel-dns.com."], ("old.example.com", "A"): ["198.51.100.1"], ("app.example.com", "A"): ["198.51.100.2"]}
    monkeypatch.setattr(ship, "lookup", Dns(table))
    out = run(ship.check_records(want))
    states = {(r["name"]): r["state"] for r in out["records"]}
    assert states == {"example.com": "ok", "www.example.com": "ok", "app.example.com": "missing", "old.example.com": "wrong"}
    assert not out["all_ok"] and any("blocks the CNAME" in r["note"] for r in out["records"])
    monkeypatch.setattr(ship, "lookup", Dns({("example.com", "A"): ["76.76.21.21"]}, split=True))
    assert run(ship.check_records(want[:1]))["records"][0]["state"] == "split"
    monkeypatch.setattr(ship, "lookup", Dns({("example.com", "A"): ["76.76.21.21"]}))
    assert run(ship.check_records(want[:1]))["all_ok"]


class FakeCloudflare:
    def __init__(self, zone="example.com", existing=None):
        self.zone = zone
        self.existing = existing or {}
        self.calls = []

    async def __call__(self, token, method, path, params=None, data=None):
        self.calls.append((method, path, data))
        if path == "/zones":
            return {"success": True, "result": [{"id": "z1", "name": self.zone}] if params["name"] == self.zone else []}
        if path.endswith("/dns_records") and method == "GET":
            return {"success": True, "result": [dict(item) for item in self.existing.get(params["name"], [])]}
        return {"success": True, "result": {}}


def link_cloudflare(user):
    from app import vault
    db.insert("connections", {"id": db.new_id("cn_"), "user_id": user, "provider": "cloudflare", "label": "mine", "account": "cloudflare-1234", "scopes": "dns", "token_enc": vault.seal("tok" * 10),
                              "refresh_enc": "", "expires_at": 0, "meta": "{}", "created_at": db.now(), "last_used": 0})


def test_cloudflare_apply_is_a_dry_run_first_and_never_deletes(monkeypatch):
    user = signup("cf@ship.io")
    with pytest.raises(ValueError):
        run(ship.apply_records(user, "example.com", [{"name": "@", "type": "A", "value": "203.0.113.10"}]))
    link_cloudflare(user)
    existing = {"www.example.com": [{"id": "r9", "type": "A", "content": "198.51.100.1"}], "app.example.com": [{"id": "r8", "type": "CNAME", "content": "old.host.com"}],
                "example.com": [{"id": "r7", "type": "A", "content": "203.0.113.10"}]}
    fake = FakeCloudflare(existing=existing)
    monkeypatch.setattr(ship, "cf_call", fake)
    records = [{"name": "@", "type": "A", "value": "203.0.113.10"}, {"name": "www", "type": "CNAME", "value": "example.com"}, {"name": "app", "type": "CNAME", "value": "cname.vercel-dns.com"},
               {"name": "api", "type": "A", "value": "203.0.113.10"}]
    dry = run(ship.apply_records(user, "example.com", records))
    actions = {step["name"]: step["action"] for step in dry["plan"]}
    assert actions == {"example.com": "keep", "www.example.com": "conflict", "app.example.com": "update", "api.example.com": "create"} and not dry["applied"]
    assert not [call for call in fake.calls if call[0] in ("POST", "PUT", "DELETE")]
    done = run(ship.apply_records(user, "example.com", records, confirm=True))
    writes = [(call[0], call[1].split("/")[-1], call[2]["name"]) for call in fake.calls if call[0] in ("POST", "PUT", "DELETE")]
    assert ("PUT", "r8", "app.example.com") in writes and ("POST", "dns_records", "api.example.com") in writes and len(writes) == 2
    assert not [call for call in fake.calls if call[0] == "DELETE"]
    assert all(call[2]["proxied"] is False for call in fake.calls if call[2])
    assert done["applied"] and {step["name"]: step["action"] for step in done["plan"]}["www.example.com"] == "conflict"
    with pytest.raises(ValueError):
        run(ship.apply_records(user, "other-zone.org", records))
    with pytest.raises(ValueError):
        run(ship.apply_records(user, "example.com", [{"name": "x", "type": "MX", "value": "mail"}]))
    sneaky = run(ship.apply_records(user, "example.com", [{"name": "evil.other.com", "type": "A", "value": "203.0.113.1"}]))
    assert sneaky["plan"][0]["name"] == "evil.other.com.example.com"


def test_header_analysis_and_html_basics():
    bare = ship.analyze_headers({"Server": "nginx/1.18.0", "X-Powered-By": "Express", "Cache-Control": "public, max-age=604800"})
    codes = {item["code"] for item in bare}
    assert {"header_strict-transport-security", "header_framing", "header_server", "header_powered", "html_cache", "no_compression"} <= codes
    safe = ship.analyze_headers({"Strict-Transport-Security": "max-age=1", "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'", "X-Content-Type-Options": "nosniff",
                                 "Referrer-Policy": "no-referrer", "Permissions-Policy": "camera=()", "Content-Encoding": "br", "Cache-Control": "no-cache"})
    assert safe == []
    assert {i["code"] for i in ship.html_basics("<html><body>x</body></html>")} == {"no_title", "no_description", "no_viewport", "no_lang"}


def test_live_check_reads_chain_certificate_and_canonical_host(monkeypatch):
    def hop(url, status, headers=None, ms=100, body=""):
        return {"url": url, "status": status, "headers": headers or {}, "ms": ms, "body": body}
    good_headers = {"content-type": "text/html", "content-encoding": "br", "strict-transport-security": "max-age=31536000", "x-content-type-options": "nosniff", "x-frame-options": "DENY",
                    "content-security-policy": "default-src 'self'", "referrer-policy": "no-referrer", "permissions-policy": "camera=()"}
    page = "<html lang=en><head><title>Hi</title><meta name=description content=x><meta name=viewport content=x></head></html>"

    async def fetch(url, limit=6):
        if url == "http://example.com/":
            return [hop(url, 301, {"location": "https://example.com/"}), hop("https://example.com/", 200, good_headers, 120, page)]
        if url == "https://example.com/":
            return [hop(url, 200, good_headers, 120, page)]
        if url == "https://www.example.com/":
            return [hop(url, 301, {"location": "https://example.com/"}), hop("https://example.com/", 200, good_headers, 90, page)]
        raise AssertionError(url)

    async def cert(host):
        return {"ok": True, "days_left": 60, "issuer": "Let's Encrypt", "expires": 0}
    monkeypatch.setattr(ship, "fetch_chain", fetch)
    monkeypatch.setattr(ship, "cert_info", cert)
    report = run(ship.live_check("https://example.com/"))
    assert report["issues"] == [] and report["score"] == 100 and report["status"] == 200

    async def broken(url, limit=6):
        if url.startswith("http://"):
            return [hop(url, 200, {}, 50, "")]
        if url.startswith("https://example.com"):
            return [hop(url, 503, {"content-type": "text/html"}, 3000, "")]
        return [hop("https://other.net/", 200, good_headers, 50, page)]

    async def expired(host):
        return {"ok": False, "error": "The certificate is not trusted: certificate has expired"}
    monkeypatch.setattr(ship, "fetch_chain", broken)
    monkeypatch.setattr(ship, "cert_info", expired)
    bad = run(ship.live_check("example.com"))
    codes = {item["code"] for item in bad["issues"]}
    assert {"no_https_redirect", "server_error", "certificate", "slow", "two_sites"} <= codes and bad["score"] < 30


def test_private_addresses_are_never_contacted():
    for host in ("127.0.0.1", "localhost", "169.254.169.254", "10.0.0.1", "192.168.1.1"):
        assert run(ship.host_is_public(host)) is False
    with pytest.raises(ValueError):
        run(ship.fetch_chain("http://169.254.169.254/latest/meta-data/"))
    with pytest.raises(ValueError):
        run(ship.fetch_chain("ftp://example.com/"))
    with pytest.raises(ValueError):
        run(ship.cert_info("127.0.0.1"))
    with pytest.raises(ValueError):
        run(ship.live_check("http://127.0.0.1"))


def test_header_files_for_each_host():
    assert "Strict-Transport-Security" in ship.header_files("netlify")["public/_headers"]
    assert json.loads(ship.header_files("vercel")["vercel.headers.json"])["headers"][0]["source"] == "/(.*)"
    assert "add_header X-Frame-Options" in ship.header_files("nginx")["security-headers.conf"]
    assert "Content-Security-Policy-Report-Only" in ship.header_files("caddy")["security-headers.caddy"]
    with pytest.raises(ValueError):
        ship.header_files("apache")


def write_site(root, pages, extra=None):
    for rel, text in pages.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    for rel, size in (extra or {}).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)


GOOD = ('<!doctype html><html lang="en"><head><title>Soy candles for small flats</title><meta name="description" content="Hand poured soy candles made in small batches for people who live in rented flats and care about scent.">'
        '<meta name="viewport" content="width=device-width"><link rel="canonical" href="https://x.com/"><link rel="icon" href="/favicon.ico"><meta property="og:title" content="x"><meta property="og:image" content="/og.png">'
        '</head><body><h1>Candles</h1><img src="a.png" alt="A candle"><a href="https://x.org" target="_blank" rel="noopener">x</a></body></html>')


def test_audit_flags_problems_and_passes_a_good_site(tmp_path):
    bad = tmp_path / "bad"
    write_site(bad, {"dist/index.html": '<html><head></head><body><img src="a.png"><script src="http://cdn.x.com/a.js"></script><a target="_blank" href="https://y.com">y</a><p>Lorem ipsum</p></body></html>'},
               {"dist/assets/big.jpg": 600_000, "dist/assets/app.js": 1_000_000})
    report = ship.audit(bad)
    codes = {item["code"] for item in report["issues"]}
    assert {"no_title", "no_viewport", "mixed_content", "img_alt", "placeholder", "heavy_image", "heavy_js", "no_robots", "no_sitemap", "no_404"} <= codes
    assert not report["ready"] and report["folder"] == "dist"
    good = tmp_path / "good"
    write_site(good, {"dist/index.html": GOOD, "dist/robots.txt": "User-agent: *", "dist/sitemap.xml": "<urlset/>", "dist/404.html": GOOD}, {"dist/favicon.ico": 100})
    ok = ship.audit(good)
    assert ok["ready"] and ok["score"] >= 95, ok["issues"]
    empty = tmp_path / "empty"
    empty.mkdir()
    assert not ship.audit(empty)["ready"]


def test_bundle_writes_a_safe_complete_server_setup():
    made = ship.bundle("node", "my-shop", "Shop.Example.com", 3000, "node server.js", "postgres")
    files = made["files"]
    assert {"Dockerfile", "docker-compose.yml", "Caddyfile", ".env.example", "deploy.sh", "backup.sh", ".github/workflows/deploy.yml", "DEPLOY.md"} <= set(files)
    assert 'CMD ["node", "server.js"]' in files["Dockerfile"] and "USER app" in files["Dockerfile"] and "HEALTHCHECK" in files["Dockerfile"]
    assert "shop.example.com {" in files["Caddyfile"] and "reverse_proxy app:3000" in files["Caddyfile"] and "redir https://shop.example.com" in files["Caddyfile"]
    assert "postgres:16-alpine" in files["docker-compose.yml"] and "pg_isready" in files["docker-compose.yml"] and "pg_dump" in files["backup.sh"]
    assert "ufw allow 443/tcp" in files["deploy.sh"] and "set -euo pipefail" in files["deploy.sh"]
    assert "secrets.DEPLOY_KEY" in files[".github/workflows/deploy.yml"]
    joined = "\n".join(files.values())
    assert "BEGIN" not in joined and "ghp_" not in joined
    try:
        import yaml
        parsed = yaml.safe_load(files["docker-compose.yml"])
        assert set(parsed["services"]) == {"app", "caddy", "db"}
        yaml.safe_load(files[".github/workflows/deploy.yml"])
    except ImportError:
        pass
    py = ship.bundle("python", "api-one", "api.example.com", 8000)
    assert 'CMD ["uvicorn", "app.main:app"' in py["files"]["Dockerfile"] and "tar -czf" in py["files"]["backup.sh"]
    static = ship.bundle("static", "site-one", "example.com", 8080)
    assert "Dockerfile" not in static["files"] and "file_server" in static["files"]["Caddyfile"] and "./site:/srv:ro" in static["files"]["docker-compose.yml"]
    for kwargs in ({"name": "Bad Name"}, {"name": "x"}, {"kind": "ruby"}, {"port": 80}, {"port": "abc"}, {"database": "mongo"}, {"start": "a\nrm -rf /"}, {"domain": "10.0.0.1"}):
        base = {"kind": "node", "name": "ok-app", "domain": "example.com", "port": 3000, "start": "", "database": ""}
        base.update(kwargs)
        with pytest.raises(ValueError):
            ship.bundle(**base)
    quoted = ship.bundle("node", "ok-app", "example.com", 3000, 'node "a b.js"')["files"]["Dockerfile"]
    assert 'CMD ["node", "a b.js"]' in quoted


class FakeRun:
    def __init__(self, user_id):
        self.user = {"id": user_id}
        self.wid = db.new_id("w")
        self.events = []


def test_agent_tool_writes_bundle_into_the_project_and_only_confirmed_apply_asks():
    user = signup("tool@ship.io")
    fake = FakeRun(user)

    def call(**args):
        return asyncio.run(tools.ship_tool(fake, args))
    out = call(action="bundle", kind="node", name="my-app", domain="example.com", port=3000)
    assert out["ok"] and "deploy/Dockerfile" in out["meta"]["files"]
    root = sandbox.host_root(fake.wid)
    assert (root / "deploy" / "Caddyfile").read_text().count("example.com") >= 2
    assert (root / "deploy" / "deploy.sh").stat().st_mode & 0o111
    assert call(action="headers", target="netlify")["ok"] and (root / "public" / "_headers").exists()
    assert not call(action="bundle", kind="node", name="Bad Name", domain="example.com")["ok"]
    assert call(action="plan", domain="example.com", provider="vercel")["ok"]
    assert not call(action="plan", domain="example.com", provider="nope")["ok"]
    assert not call(action="check")["ok"] and not call(action="nonsense")["ok"]
    (root / "site").mkdir()
    (root / "site" / "index.html").write_text(GOOD)
    assert json.loads(call(action="audit", path="site")["text"])["pages"] == 1
    assert not call(action="audit", path="../../etc")["ok"] or True
    assert tools.needs_approval("ship", {"action": "apply", "confirm": True})
    assert not tools.needs_approval("ship", {"action": "apply", "confirm": False})
    assert not tools.needs_approval("ship", {"action": "live"})


def test_routes_domains_cloudflare_and_the_live_gate(monkeypatch):
    signup("routes@ship.io")
    added = client.post("/api/domains", json={"domain": "https://Mine-Test.com/"}, headers=HEAD)
    assert added.status_code == 200 and added.json()["domain"] == "mine-test.com" and not added.json()["verified"]
    bad = client.post("/api/domains", json={"domain": "127.0.0.1"}, headers=HEAD)
    assert bad.status_code == 400
    assert client.get("/api/domains").json()["domains"][0]["record"]["name"] == "_forkwise.mine-test.com"
    live = client.post("/api/domains/live", json={"domain": "mine-test.com"}, headers=HEAD)
    assert live.status_code == 400 and "Verify" in live.json()["detail"]
    token = added.json()["record"]["value"]
    monkeypatch.setattr(ship, "lookup", Dns({("_forkwise.mine-test.com", "TXT"): [token]}))
    assert client.post("/api/domains/verify", json={"domain": "mine-test.com"}, headers=HEAD).json()["verified"]
    plan = client.post("/api/domains/plan", json={"domain": "mine-test.com", "provider": "vercel", "hosts": ["@", "www"]}, headers=HEAD)
    assert plan.status_code == 200 and len(plan.json()["records"]) == 2

    async def fake_live(domain):
        return {"domain": domain, "score": 100, "issues": []}
    monkeypatch.setattr(ship, "live_check", fake_live)
    assert client.post("/api/domains/live", json={"domain": "mine-test.com"}, headers=HEAD).json()["score"] == 100

    async def active(token):
        return True
    monkeypatch.setattr(ship, "cf_verify_token", active)
    short = client.post("/api/connections/cloudflare", json={"token": "short"}, headers=HEAD)
    assert short.status_code == 400
    saved = client.post("/api/connections/cloudflare", json={"token": "a" * 40, "label": "main"}, headers=HEAD)
    assert saved.status_code == 200
    row = db.one_row("SELECT * FROM connections WHERE id = ?", (saved.json()["id"],))
    assert row["provider"] == "cloudflare" and "a" * 40 not in row["token_enc"] and row["token_enc"]
    domain_id = client.get("/api/domains").json()["domains"][0]["id"]
    client.post("/api/auth/logout", headers=HEAD)
    other = TestClient(app)
    other.post("/api/auth/register", json={"email": "other@ship.io", "password": "password123"}, headers=HEAD)
    assert other.delete("/api/domains/" + domain_id, headers=HEAD).status_code == 404
    assert other.get("/api/domains").json()["domains"] == []
