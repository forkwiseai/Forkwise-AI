import asyncio
import json
import re
import traceback
from urllib.parse import urljoin, unquote
import httpx
from fastapi import Request, WebSocket
from fastapi.responses import Response, StreamingResponse, HTMLResponse, RedirectResponse
from app import config
from app.agent import sandbox

HOP = ["connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade", "host", "cookie", "content-length"]
DROP_BACK = ["connection", "keep-alive", "transfer-encoding", "content-length", "set-cookie"]
CLIENT = None
HOST_PATTERN = re.compile(r"^p-(w[0-9a-f]{16})-([0-9]{2,5})\.")
WAKING = {}


def client():
    global CLIENT
    if CLIENT is None:
        CLIENT = httpx.AsyncClient(timeout=httpx.Timeout(connect=5, read=120, write=60, pool=10), follow_redirects=False)
    return CLIENT


def waiting_page(text):
    page = "<!doctype html><html><head><meta charset='utf-8'><meta http-equiv='refresh' content='3'>"
    page = page + "<style>body{margin:0;height:100vh;display:grid;place-items:center;background:#0b0e1f;color:#c9cbe8;font:15px system-ui}"
    page = page + ".dot{width:10px;height:10px;border-radius:50%;background:linear-gradient(135deg,#8b7bff,#3fb6f5);display:inline-block;margin-right:10px;animation:p 1s infinite alternate}"
    page = page + "@keyframes p{to{opacity:.3;transform:scale(.7)}}</style></head><body><div><span class='dot'></span>" + text + "</div></body></html>"
    return HTMLResponse(page, status_code=503)


async def wake(wid, port):
    if wid in WAKING:
        return
    WAKING[wid] = True
    try:
        await sandbox.ensure(wid)
        path = sandbox.host_root(wid) / ".forkwise" / "preview.json"
        if not path.exists():
            return
        info = json.loads(path.read_text(encoding="utf-8"))
        if int(info.get("port", 0)) != int(port) or not info.get("command"):
            return
        running = False
        for job in sandbox.read_jobs(wid):
            if job["command"] == info["command"] and await sandbox.job_alive(wid, job):
                running = True
        if not running:
            await sandbox.start_background(wid, info["command"], "preview")
            await asyncio.sleep(4)
    finally:
        WAKING.pop(wid, None)


def error_page(title, detail):
    page = "<!doctype html><html><head><meta charset='utf-8'><style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0e1f;color:#c9cbe8;font:15px system-ui}"
    page = page + ".box{max-width:520px;padding:28px;border:1px solid #2a2e5c;border-radius:16px;background:#11142e}h1{font-size:18px;margin:0 0 10px;color:#fff}"
    page = page + "code{display:block;margin-top:14px;padding:12px;border-radius:10px;background:#0b0e1f;color:#ff9db0;font:13px ui-monospace,monospace;white-space:pre-wrap;word-break:break-word}</style></head><body><div class='box'>"
    page = page + "<h1>" + title + "</h1><div>The preview could not show this page. Ask Forkwise to check the app logs and fix it.</div><code>" + detail.replace("<", "&lt;") + "</code></div></body></html>"
    return HTMLResponse(page, status_code=502)


def patch_script(prefix, spa=False):
    """Runs first in every proxied page. Root paths in fetch, XHR and EventSource get the preview prefix. For single
    page apps the prefix is also taken out of the address bar, so client routers (React Router, Vue Router, Next)
    see "/" and "/cart" instead of "/p/<id>/<port>/" and match their routes; a cookie remembers the preview so a
    reload of "/cart" comes back here (see remember_redirect)."""
    code = "(function(){var P=" + json.dumps(prefix) + ";function f(u){return typeof u==='string'&&u.charAt(0)==='/'&&u.charAt(1)!=='/'&&u.indexOf(P+'/')!==0&&u!==P?P+u:u}"
    code = code + "var of=window.fetch;if(of){window.fetch=function(i,o){if(typeof i==='string'){i=f(i)}else if(i&&i.url&&typeof Request!=='undefined'&&i instanceof Request){var r=new URL(i.url);if(r.origin===location.origin){var n=f(r.pathname);if(n!==r.pathname){i=new Request(n+r.search+r.hash,i)}}}return of.call(this,i,o)}}"
    code = code + "var ox=XMLHttpRequest.prototype.open;XMLHttpRequest.prototype.open=function(m,u){arguments[1]=f(u);return ox.apply(this,arguments)};"
    code = code + "if(window.EventSource){var oe=window.EventSource;window.EventSource=function(u,c){return new oe(f(u),c)};window.EventSource.prototype=oe.prototype}"
    if spa:
        code = code + "try{var L=location,p=L.pathname;if(p===P||p.indexOf(P+'/')===0){document.cookie='fw_preview='+encodeURIComponent(P)+';path=/;max-age=43200;samesite=lax'+(L.protocol==='https:'?';secure':'');history.replaceState(history.state,'',(p.slice(P.length)||'/')+L.search+L.hash)}}catch(e){}"
    code = code + "})();"
    return "<script>" + code + "</script>"


SPA_MARK = re.compile(r"<script[^>]+type\s*=\s*[\"']module[\"']|id\s*=\s*[\"'](?:root|app|__next|__nuxt|svelte)[\"']|__NEXT_DATA__|data-reactroot", re.IGNORECASE)
PREVIEW_COOKIE = re.compile(r"^/p/(w[0-9a-f]{16})/([0-9]{2,5})$")


def remember_redirect(request):
    """A reload of a single page app route ("/cart") after the shim cleaned the address bar reaches Forkwise itself.
    When the browser carries the preview cookie and no Forkwise route matched, send it back into the preview."""
    path = request.url.path
    if path.startswith(("/api/", "/p/", "/ws")) or request.method not in ("GET", "HEAD"):
        return None
    found = PREVIEW_COOKIE.match(unquote(request.cookies.get("fw_preview", "")))
    if not found or not (config.WORKSPACES_DIR / found.group(1)).exists():
        return None
    target = "/p/" + found.group(1) + "/" + found.group(2) + path
    if request.url.query:
        target = target + "?" + request.url.query
    return RedirectResponse(target, status_code=307)


IMPORT_PATH = re.compile(r"(\b(?:from|import)\s*\(?\s*)([\"'`])/(?!/)(?!p/w[0-9a-f]{16}/[0-9]+/)")
ASSET_ROOTS = "_next|_nuxt|assets|static|build|chunks|@vite|@id|@fs|@react-refresh|node_modules|src|__vite_ping|_app|_astro|js|css|img|images|fonts|media"
ASSET_LITERAL = re.compile(r"([\"'`])/((?:" + ASSET_ROOTS + r")(?:/|\b))")
FILE_LITERAL = re.compile(r"([\"'`])/(?!/)(?!p/w[0-9a-f]{16}/[0-9]+/)([^\"'`\\\s]*\.(?:png|jpe?g|gif|svg|webp|avif|ico|woff2?|ttf|otf|mp4|webm|mp3|wav|ogg|json|css|mjs|js|wasm|glb|gltf|pdf)(?:\?[^\"'`\\\s]*)?)\1")
CSS_URL = re.compile(r"url\((\\?['\"]?)/(?!/)(?!p/w[0-9a-f]{16}/[0-9]+/)")


def rewrite_js(text, prefix):
    """Module scripts and bundles name files by absolute path ("/node_modules/x.js", "/_next/..."). Under /p/<id>/<port> those would hit the Forkwise site itself and give a blank page, so they get the same prefix the HTML does. The Vite client also learns its base so hot reload uses the proxied socket."""
    text = IMPORT_PATH.sub(lambda found: found.group(1) + found.group(2) + prefix + "/", text)
    text = ASSET_LITERAL.sub(lambda found: found.group(1) + prefix + "/" + found.group(2), text)
    text = FILE_LITERAL.sub(lambda found: found.group(1) + prefix + "/" + found.group(2) + found.group(1), text)
    text = CSS_URL.sub(lambda found: "url(" + found.group(1) + prefix + "/", text)
    text = text.replace('const base$1 = "/" || "/";', 'const base$1 = ' + json.dumps(prefix + "/") + ' || "/";')
    text = text.replace('const base = "/" || "/";', 'const base = ' + json.dumps(prefix + "/") + ' || "/";')
    text = text.replace('${"/"}`;', '${' + json.dumps(prefix + "/") + '}`;')
    return text


def rewrite_html(text, prefix):
    text = re.sub(r"(\s(?:src|href|action|poster|data-src|data-href|data-url)\s*=\s*[\"'])/(?!/)", lambda found: found.group(1) + prefix + "/", text)
    text = re.sub(r"(\ssrcset\s*=\s*[\"'])/(?!/)", lambda found: found.group(1) + prefix + "/", text)
    text = CSS_URL.sub(lambda found: "url(" + found.group(1) + prefix + "/", text)
    text = IMPORT_PATH.sub(lambda found: found.group(1) + found.group(2) + prefix + "/", text)
    script = patch_script(prefix, bool(SPA_MARK.search(text)))
    head = re.search(r"<head[^>]*>", text, re.IGNORECASE)
    if head:
        return text[:head.end()] + script + text[head.end():]
    return script + text


def rewrite_css(text, prefix):
    text = CSS_URL.sub(lambda found: "url(" + found.group(1) + prefix + "/", text)
    return re.sub(r"(@import\s+)([\"'])/(?!/)", lambda found: found.group(1) + found.group(2) + prefix + "/", text)


async def forward(request, wid, port, path, prefix=""):
    try:
        return await forward_inner(request, wid, port, path, prefix)
    except Exception as problem:
        traceback.print_exc()
        return error_page("Preview error", type(problem).__name__ + ": " + str(problem)[:400])


async def forward_inner(request, wid, port, path, prefix):
    if not (config.WORKSPACES_DIR / wid).exists():
        return HTMLResponse("Preview not found.", status_code=404)
    sandbox.touch(wid)
    address = await sandbox.box_address(wid)
    if address == "":
        asyncio.get_running_loop().create_task(wake(wid, port))
        return waiting_page("Waking up the preview...")
    url = "http://" + address + ":" + str(port) + "/" + path
    if request.url.query:
        url = url + "?" + request.url.query
    headers = {}
    for key in request.headers.keys():
        if key.lower() not in HOP:
            headers[key] = request.headers[key]
    headers["host"] = "localhost:" + str(port)
    headers["accept-encoding"] = "identity"
    body = await request.body()
    try:
        upstream = client().build_request(request.method, url, headers=headers, content=body)
        response = await client().send(upstream, stream=True)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.PoolTimeout):
        asyncio.get_running_loop().create_task(wake(wid, port))
        return waiting_page("Starting the app on port " + str(port) + "...")
    except httpx.HTTPError as problem:
        return error_page("The app closed the connection", type(problem).__name__ + ": " + str(problem)[:300])
    back = {}
    for key in response.headers.keys():
        if key.lower() not in DROP_BACK:
            back[key] = response.headers[key]
    back["cache-control"] = "no-store"
    if prefix != "":
        for key in list(back.keys()):
            if key.lower() == "location" and back[key].startswith("/") and not back[key].startswith("//") and not back[key].startswith(prefix + "/"):
                back[key] = prefix + back[key]
    kind = response.headers.get("content-type", "").lower()
    is_js = "javascript" in kind or "ecmascript" in kind
    if prefix != "" and request.method == "GET" and response.status_code == 200 and (kind.startswith("text/html") or kind.startswith("text/css") or is_js):
        raw = await response.aread()
        await response.aclose()
        if len(raw) < 8000000:
            text = raw.decode("utf-8", "replace")
            if kind.startswith("text/html"):
                text = rewrite_html(text, prefix)
            elif is_js:
                text = rewrite_js(text, prefix)
            else:
                text = rewrite_css(text, prefix)
            return Response(text.encode("utf-8"), status_code=200, headers=back)
        return Response(raw, status_code=200, headers=back)

    async def body_stream():
        try:
            async for chunk in response.aiter_raw():
                yield chunk
        finally:
            await response.aclose()

    return StreamingResponse(body_stream(), status_code=response.status_code, headers=back)


REF_PAGE = re.compile(r"""(?:\s(?:src|href)\s*=\s*|\bfrom\s*|\bimport\s*\(?\s*|@import\s+|url\()\s*(?:["']([^"'\s)>]+)["']|([^"'\s)>]+))""", re.IGNORECASE)
REF_MODULE = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*)["']([^"']+)["']""")
REF_SHAPE = re.compile(r"^[A-Za-z0-9@._~%+=&?/:-]+$")


def local_refs(text, base, module=False):
    found = []
    pattern = REF_MODULE if module else REF_PAGE
    for match in pattern.finditer(text):
        ref = (match.group(1) or (match.group(2) if match.lastindex and match.lastindex > 1 else "") or "").strip()
        if ref == "" or ref.startswith(("#", "data:", "mailto:", "tel:", "javascript:", "blob:", "http:", "https:", "//")):
            continue
        if not REF_SHAPE.match(ref) or ref.endswith("*") or "." not in ref.split("?")[0].rsplit("/", 1)[-1] and not ref.startswith("/@"):
            continue
        if ref.startswith("/"):
            found.append(ref)
        elif ref.startswith("."):
            found.append(urljoin(base, ref))
    return found


async def audit(wid, port, path="/", site=None):
    """Loads the preview the way a visitor's browser does, through the real proxy (so path rewriting and redirects
    are exercised), and returns what fails: files that answer 4xx/5xx, absolute paths the proxy missed, and
    redirects that leave the preview. The agent's own check talks to localhost and never sees these."""
    if site is None:
        from app.main import app as site
    prefix = "" if config.PREVIEW_HOST else "/p/" + wid + "/" + str(port)
    base = "http://p-" + wid + "-" + str(port) + "." + config.PREVIEW_HOST if config.PREVIEW_HOST else "http://forkwise.local"
    problems = []
    seen = {}
    transport = httpx.ASGITransport(app=site)
    async with httpx.AsyncClient(transport=transport, base_url=base, timeout=60) as visitor:
        queue = [prefix + (path if path.startswith("/") else "/" + path)]
        while queue and len(seen) < 60:
            target = queue.pop(0)
            if target in seen:
                continue
            seen[target] = 0
            try:
                reply = await visitor.get(target)
            except Exception as error:
                problems.append(target + " could not be loaded (" + type(error).__name__ + ")")
                continue
            seen[target] = reply.status_code
            if 300 <= reply.status_code < 400:
                where = reply.headers.get("location", "")
                if where.startswith("/") and prefix and not where.startswith(prefix + "/"):
                    problems.append(target + " redirects to " + where + ", which is outside the preview")
                elif where.startswith("/") or where.startswith(base):
                    queue.append(where.replace(base, ""))
                continue
            if reply.status_code >= 400:
                problems.append(target.replace(prefix, "", 1) + " answers HTTP " + str(reply.status_code))
                continue
            kind = reply.headers.get("content-type", "").lower()
            if not (kind.startswith("text/html") or kind.startswith("text/css") or "javascript" in kind):
                continue
            text = reply.text
            if prefix:
                for leak in IMPORT_PATH.finditer(text):
                    problems.append(target.replace(prefix, "", 1) + " still imports an absolute path the preview cannot serve")
                    break
            for ref in local_refs(text, "http://x" + target, module="javascript" in kind):
                ref = ref.replace("http://x", "")
                if prefix and not ref.startswith(prefix + "/"):
                    if len(problems) < 20:
                        problems.append(target.replace(prefix, "", 1) + " points at " + ref.split("?")[0] + " which is outside the preview")
                    continue
                if ref not in seen and ref not in queue:
                    queue.append(ref)
    return problems[:12]


async def by_path(wid: str, port: int, path: str, request: Request):
    return await forward(request, wid, port, path, "/p/" + wid + "/" + str(port))


async def by_path_root(wid: str, port: int, request: Request):
    return RedirectResponse("/p/" + wid + "/" + str(port) + "/")


def match_host(host):
    if not config.PREVIEW_HOST:
        return None
    host = (host or "").split(":")[0].lower()
    if not host.endswith("." + config.PREVIEW_HOST.lower()):
        return None
    found = HOST_PATTERN.match(host)
    if not found:
        return None
    return found.group(1), int(found.group(2))


async def pipe_socket(websocket, wid, port, path):
    """Hot reload and live features use a WebSocket to the dev server. Carry it to the app inside the sandbox."""
    from websockets.asyncio.client import connect
    from websockets.exceptions import ConnectionClosed
    if not (config.WORKSPACES_DIR / wid).exists():
        await websocket.close(code=4404)
        return
    sandbox.touch(wid)
    address = await sandbox.box_address(wid)
    if address == "":
        await websocket.close(code=1013)
        return
    wanted = [item.strip() for item in (websocket.headers.get("sec-websocket-protocol") or "").split(",") if item.strip()]
    url = "ws://" + address + ":" + str(port) + "/" + path
    if websocket.url.query:
        url = url + "?" + websocket.url.query
    try:
        async with connect(url, subprotocols=wanted or None, additional_headers={"Origin": "http://localhost:" + str(port), "Host": "localhost:" + str(port)}, open_timeout=8, max_size=None) as upstream:
            await websocket.accept(subprotocol=upstream.subprotocol)

            async def up():
                while True:
                    message = await websocket.receive()
                    if message["type"] == "websocket.disconnect":
                        break
                    if message.get("text") is not None:
                        await upstream.send(message["text"])
                    elif message.get("bytes") is not None:
                        await upstream.send(message["bytes"])

            async def down():
                async for message in upstream:
                    if isinstance(message, bytes):
                        await websocket.send_bytes(message)
                    else:
                        await websocket.send_text(message)

            tasks = [asyncio.create_task(up()), asyncio.create_task(down())]
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in tasks:
                task.cancel()
    except (OSError, ConnectionClosed, asyncio.TimeoutError, Exception):
        try:
            await websocket.close(code=1011)
        except Exception:
            pass


async def socket_by_path(websocket: WebSocket, wid: str, port: int, path: str):
    await pipe_socket(websocket, wid, port, path)


async def socket_by_host(websocket: WebSocket, path: str):
    found = match_host(websocket.headers.get("host"))
    if not found:
        await websocket.close(code=4404)
        return
    await pipe_socket(websocket, found[0], found[1], path)


def register_routes(app):
    app.add_api_route("/p/{wid}/{port}/{path:path}", by_path, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
    app.add_api_route("/p/{wid}/{port}", by_path_root, methods=["GET"])
    app.add_api_websocket_route("/p/{wid}/{port}/{path:path}", socket_by_path)


def register_late(app):
    app.add_api_websocket_route("/{path:path}", socket_by_host)
