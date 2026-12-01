import sys
from pathlib import Path


def ensure_playwright():
    """The image's browsers belong to playwright 1.49.1. If the Python package is missing (an image built before it
    was added), install exactly that version for this user instead of failing every screenshot."""
    try:
        import playwright  # noqa: F401
        return
    except ImportError:
        pass
    import site
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "--user", "--quiet", "--disable-pip-version-check", "playwright==1.49.1"], check=False, timeout=240)
    user_site = site.getusersitepackages()
    if user_site not in sys.path:
        sys.path.append(user_site)


ensure_playwright()
from playwright.sync_api import sync_playwright  # noqa: E402

url = sys.argv[1]
out = sys.argv[2]
width = int(sys.argv[3]) if len(sys.argv) > 3 else 1280
full = len(sys.argv) > 4 and sys.argv[4] == "1"
wait = int(sys.argv[5]) if len(sys.argv) > 5 else 800
height = 800
if width < 600:
    height = 844

logs = []
errors = []


def on_console(message):
    if message.type in ["error", "warning"]:
        logs.append(message.type + ": " + message.text[:500])


def on_error(error):
    text = str(error)[:500]
    stack = getattr(error, "stack", "") or ""
    first = [line.strip() for line in stack.splitlines()[1:3] if line.strip()]
    errors.append(text + (" (" + " / ".join(first)[:200] + ")" if first else ""))


def on_failed(request):
    logs.append("request failed: " + request.url[:200] + " " + str(request.failure))


Path(out).parent.mkdir(parents=True, exist_ok=True)
with sync_playwright() as player:
    browser = player.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
    page.on("console", on_console)
    page.on("pageerror", on_error)
    page.on("requestfailed", on_failed)
    status = 0
    try:
        response = page.goto(url, wait_until="networkidle", timeout=45000)
        if response is not None:
            status = response.status
    except Exception as problem:
        logs.append("load: " + str(problem)[:300])
    page.wait_for_timeout(wait)
    page.screenshot(path=out, full_page=full)
    title = page.title()
    try:
        text = page.inner_text("body")[:3000]
    except Exception:
        text = ""
    try:
        shape = page.evaluate("""() => {
            const mount = document.querySelector('#root, #app, #__next, [data-reactroot]');
            const scripts = [...document.scripts].map(s => s.src || '');
            return {mount: mount ? mount.id || 'root' : '', empty: mount ? mount.children.length === 0 : false,
                    built: scripts.some(src => /\\/assets\\/[^/]+-[A-Za-z0-9_-]{8}\\.js/.test(src)),
                    dev: scripts.some(src => src.includes('@vite/client')) || !!document.querySelector('script[src*="@vite/client"]')}
        }""")
    except Exception:
        shape = {}
    browser.close()

print("URL: " + url + "  HTTP " + str(status))
print("Title: " + title)
errors = list(dict.fromkeys(errors))
logs = list(dict.fromkeys(logs))
if errors:
    print("Page errors:")
    for line in errors[:15]:
        print("  " + line)
if logs:
    print("Console:")
    for line in logs[:25]:
        print("  " + line)
if not errors and not logs:
    print("No console errors.")
blank = not text.strip() or bool(shape.get("empty"))
if blank:
    print("THE PAGE IS BLANK: nothing was drawn" + (" (#" + shape.get("mount") + " is empty)" if shape.get("mount") else "") + ".")
    if errors or any(line.startswith("error") for line in logs):
        print("  Cause: the JavaScript error above stopped the app before it drew anything. Fix that error first; do not change URLs or libraries to work around it.")
    if shape.get("built") and not shape.get("dev"):
        print("  This is a production build, which hides React's error messages (you only see 'Error'). Run the dev server (npm run dev) for the preview to read the real message, for example 'You cannot render a <Router> inside another <Router>'.")
    if not errors and not logs:
        print("  No error was logged: check that the app mounts into the element index.html has, and that the route for this address exists.")
print("Visible text (start):")
print(text)
