from app.routes import preview

P = "/p/wabc0123456789abc/5173"


def test_module_imports_get_the_prefix():
    code = 'import React from "/node_modules/.vite/deps/react.js?v=1";\nimport "/src/index.css";\nconst m = await import("/src/page.jsx");\nexport * from "/src/x.js";'
    out = preview.rewrite_js(code, P)
    assert 'from "' + P + '/node_modules/.vite/deps/react.js?v=1"' in out
    assert 'import "' + P + '/src/index.css"' in out
    assert 'import("' + P + '/src/page.jsx")' in out
    assert 'from "' + P + '/src/x.js"' in out


def test_rewriting_twice_does_not_double_the_prefix():
    code = 'import a from "/node_modules/a.js"; const u = "/logo.svg?import"; x = url(/fonts/a.woff2)'
    once = preview.rewrite_js(code, P)
    assert preview.rewrite_js(once, P) == once
    assert P + P not in once


def test_asset_strings_and_default_exports():
    out = preview.rewrite_js('export default "/logo.svg"; const a = "/_next/static/chunks/x.js"; const b = "/api/items";', P)
    assert '"' + P + '/logo.svg"' in out
    assert '"' + P + '/_next/static/chunks/x.js"' in out
    assert '"/api/items"' in out  # API calls are handled by the fetch patch, not by the file rewrite


def test_external_and_protocol_relative_urls_are_left_alone():
    code = 'import x from "https://esm.sh/react"; const a = "//cdn.example.com/a.js"; const b = "https://x.dev/a.png";'
    assert preview.rewrite_js(code, P) == code


def test_vite_client_learns_its_base():
    out = preview.rewrite_js('const base$1 = "/" || "/";\nconst socketHost = `${null || importMetaUrl.hostname}:${hmrPort || importMetaUrl.port}${"/"}`;\nconst base = "/" || "/";', P)
    assert '"' + P + '/" || "/"' in out
    assert '${"' + P + '/"}`' in out


def test_html_inline_module_and_attributes():
    html = '<html><head><title>x</title></head><body><link href="/a.css"><img src="/i.png" srcset="/i2.png 2x"><script type="module">import { x } from "/@react-refresh"</script><div style="background:url(/bg.png)"></div></body></html>'
    out = preview.rewrite_html(html, P)
    assert 'href="' + P + '/a.css"' in out
    assert 'src="' + P + '/i.png"' in out
    assert 'srcset="' + P + '/i2.png 2x"' in out
    assert 'from "' + P + '/@react-refresh"' in out
    assert "url(" + P + "/bg.png)" in out
    assert out.count(P + P) == 0


def test_css_imports_and_urls():
    out = preview.rewrite_css('@import "/base.css"; .a{background:url("/x.png")} .b{background:url(//cdn/x.png)}', P)
    assert '@import "' + P + '/base.css"' in out
    assert 'url("' + P + '/x.png")' in out
    assert "url(//cdn/x.png)" in out


def test_local_refs_ignore_comments_and_external_links():
    refs = preview.local_refs('/* x */ import a from "/node_modules/a.js"; import b from "https://esm.sh/b"; import("./c.js"); // MyComponent', "http://x/src/m.js", module=True)
    assert refs == ["/node_modules/a.js", "http://x/src/c.js"]


def test_page_refs_find_scripts_styles_and_images():
    html = '<link href="/a.css"><script type="module" src="/src/main.jsx"></script><img src="logo.png"><a href="#top">x</a><a href="https://x.dev/y.js">y</a>'
    assert preview.local_refs(html, "http://x/")[:2] == ["/a.css", "/src/main.jsx"]


def test_single_page_apps_get_a_clean_address_for_their_router():
    spa = preview.rewrite_html('<html><head></head><body><div id="root"></div><script type="module" src="/src/main.jsx"></script></body></html>', P)
    assert "history.replaceState" in spa and "fw_preview=" in spa
    plain = preview.rewrite_html("<html><head></head><body><a href='/about.html'>About</a></body></html>", P)
    assert "history.replaceState" not in plain and 'fetch' in plain


def test_reload_of_a_client_route_returns_to_the_preview(monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app import config, main
    monkeypatch.setattr(config, "WORKSPACES_DIR", tmp_path)
    (tmp_path / "wabc0123456789abc").mkdir()
    client = TestClient(main.app)
    client.cookies.set("fw_preview", "/p/wabc0123456789abc/5173")
    back = client.get("/cart?x=1", follow_redirects=False)
    assert back.status_code == 307 and back.headers["location"] == P + "/cart?x=1"
    assert client.get("/api/does-not-exist", follow_redirects=False).status_code == 404
    client.cookies.set("fw_preview", "/p/wdeadbeefdeadbeef/5173")
    assert client.get("/cart", follow_redirects=False).status_code == 404
    client.cookies.clear()
    assert client.get("/cart", follow_redirects=False).status_code == 404
