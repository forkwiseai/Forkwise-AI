import os
import re
from pathlib import Path


def load_env_file(path):
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line == "" or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key not in os.environ:
            os.environ[key] = value


ROOT = Path(__file__).resolve().parent.parent
load_env_file(Path(os.getenv("ENV_FILE", str(ROOT / ".env"))))


def text(name, default=""):
    return os.getenv(name, default)


def number(name, default):
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def flag(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ["1", "true", "yes", "on"]


DATA_DIR = Path(text("DATA_DIR", str(ROOT / "data"))).resolve()
PORT = number("PORT", 5000)
WORKSPACES_DIR = DATA_DIR / "workspaces"
CHECKPOINTS_DIR = DATA_DIR / "checkpoints"
TOOLS_DIR = DATA_DIR / "tools"
DB_PATH = DATA_DIR / "forkwise.db"
SITE_URL = text("SITE_URL", "http://localhost:5173").rstrip("/")
DOWNLOAD_BASE_URL = text("DOWNLOAD_BASE_URL", "https://github.com/hoomanyyy/forkwise-releases/releases/download/current").rstrip("/")
API_URL = text("API_URL", "http://localhost:5000").rstrip("/")
SECURE_COOKIES = flag("SECURE_COOKIES", API_URL.startswith("https"))
COOKIE_DOMAIN = text("COOKIE_DOMAIN", "")
FRONTEND_URLS = []
for item in text("FRONTEND_URLS", SITE_URL + ",http://localhost:5173").split(","):
    if item.strip():
        FRONTEND_URLS.append(item.strip().rstrip("/"))

SMTP_HOST = text("SMTP_HOST")
SMTP_PORT = number("SMTP_PORT", 587)
SMTP_USER = text("SMTP_USER")
SMTP_PASS = text("SMTP_PASS")
SMTP_FROM = text("SMTP_FROM", SMTP_USER)
SMTP_TLS = flag("SMTP_TLS", True)
OPEN_SIGNUP = flag("OPEN_SIGNUP", True)
# Abuse limits for the unauthenticated email paths, per client address (see app/ratelimit.py).
# The defaults leave room for a shared address -- an office, a classroom, a hackathon behind
# one NAT -- while stopping one address from creating accounts or spraying verification and
# password-reset emails without limit. 0 turns a limit off.
SIGNUP_IP_PER_DAY = number("SIGNUP_IP_PER_DAY", 20)
CODE_IP_PER_HOUR = number("CODE_IP_PER_HOUR", 30)
# A ceiling on all verification and reset emails together, so a spray spread over many
# addresses still cannot burn the sending domain's reputation in an hour. Raise it before
# a launch moment that could honestly send more than this in an hour.
CODE_GLOBAL_PER_HOUR = number("CODE_GLOBAL_PER_HOUR", 300)
ADMIN_EMAILS = []
for item in text("ADMIN_EMAILS").split(","):
    if item.strip():
        ADMIN_EMAILS.append(item.strip().lower())

SANDBOX = text("SANDBOX", "docker")
SANDBOX_IMAGE = text("SANDBOX_IMAGE", "forkwise-sandbox")
SANDBOX_MEMORY = text("SANDBOX_MEMORY", "2g")
SANDBOX_CPUS = text("SANDBOX_CPUS", "1.5")
SANDBOX_PIDS = text("SANDBOX_PIDS", "512")
SANDBOX_NETWORK = text("SANDBOX_NETWORK", "forkwise-net")
SANDBOX_SUBNET = text("SANDBOX_SUBNET", "172.30.0.0/16")
SANDBOX_RUNTIME = text("SANDBOX_RUNTIME", "")
SANDBOX_IDLE_MINUTES = number("SANDBOX_IDLE_MINUTES", 30)
SANDBOX_UID = number("SANDBOX_UID", 1000)

PREVIEW_HOST = text("PREVIEW_HOST", "")
# Forkwise for Chrome: the ID the Chrome Web Store gave the extension (empty until it is published).
CHROME_EXTENSION_ID = text("CHROME_EXTENSION_ID", "")
PREVIEW_SCHEME = text("PREVIEW_SCHEME", "https")

MAX_STEPS = number("AGENT_MAX_STEPS", 200)
MAX_UPLOAD_MB = number("MAX_UPLOAD_MB", 200)
DAILY_TOKEN_LIMIT = number("DAILY_TOKEN_LIMIT", 0)
# Tokens a day for each plan. 0 means no limit for that plan.
FREE_DAILY_TOKENS = number("FREE_DAILY_TOKENS", DAILY_TOKEN_LIMIT or 1000000)
PRO_DAILY_TOKENS = number("PRO_DAILY_TOKENS", 5000000)
PREMIUM_DAILY_TOKENS = number("PREMIUM_DAILY_TOKENS", 14000000)
FREE_WEEKLY_TOKENS = number("FREE_WEEKLY_TOKENS", 0)
# How much one input token counts toward the free plan's token limit. An agent sends its whole context again on every
# step, mostly the same text (cached by the providers), so counting it in full used a day's limit on one small task.
INPUT_TOKEN_WEIGHT = float(text("INPUT_TOKEN_WEIGHT", "0.35") or "0.35")
# A task that started under the limit may finish up to this many times the daily limit, instead of stopping half done.
FINISH_GRACE = float(text("LIMIT_FINISH_GRACE", "1.5") or "1.5")
# How many tasks may run at the same time. Usage is only written when a task ends, so without this
# one account could start parallel chats that each spend the full daily/weekly allowance. 0 means
# no limit for that group. The global cap protects the host (every run holds a sandbox); size it to
# the server -- roughly 10 concurrent runs is the comfort ceiling of a mid-size host.
CONCURRENT_FREE = number("CONCURRENT_FREE", 1)
CONCURRENT_PRO = number("CONCURRENT_PRO", 2)
CONCURRENT_PREMIUM = number("CONCURRENT_PREMIUM", 4)
CONCURRENT_BYOK = number("CONCURRENT_BYOK", 2)
CONCURRENT_GLOBAL = number("CONCURRENT_GLOBAL", 10)

SEARCH_API_KEY = text("BRAVE_API_KEY")
# Managed search: Serper returns Google's results and Google News (good in Persian); Tavily returns results with
# their page text. Either key is optional; with none, the free engines and Google News RSS are used.
SERPER_API_KEY = text("SERPER_API_KEY")
TAVILY_API_KEY = text("TAVILY_API_KEY")
# A reader for pages that need JavaScript (r.jina.ai renders them and returns text). "off" turns it off.
READER = text("WEB_READER", "jina").lower()
JINA_API_KEY = text("JINA_API_KEY")
SEARXNG_URL = text("SEARXNG_URL").rstrip("/")


def read_models():
    models = []
    main_url = text("LLM_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
    main_key = text("LLM_API_KEY")
    add_models(models, "main", main_url, main_key, text("LLM_MODELS"), flag("LLM_VISION", True), flag("LLM_FREE", False))
    for index in range(1, 10):
        prefix = "PROVIDER_" + str(index) + "_"
        url = text(prefix + "URL").rstrip("/")
        key = text(prefix + "KEY")
        if url and key:
            add_models(models, "p" + str(index), url, key, text(prefix + "MODELS"), flag(prefix + "VISION", False), flag(prefix + "FREE", False))
    return models


def add_models(models, provider, url, key, spec, vision, free=False):
    for item in spec.split(","):
        item = item.strip()
        if item == "":
            continue
        model_id = item
        label = ""
        size = number("LLM_CONTEXT", 128000)
        if "|" in item:
            item, size_text = item.rsplit("|", 1)
            model_id = item
            if size_text.strip().isdigit():
                size = int(size_text.strip())
        if "=" in item:
            model_id, label = item.split("=", 1)
        model_id = model_id.strip()
        if label.strip() == "":
            label = model_id.split("/")[-1]
        models.append({
            "key": provider + ":" + model_id,
            "id": model_id,
            "label": label.strip(),
            "url": url,
            "api_key": key,
            "vision": vision,
            "context": size,
            # free: the key is on a no-billing tier (NVIDIA build, Groq free, Gemini free, Mistral free...), so a call
            # costs Forkwise nothing and must not count against a plan's dollar limit.
            "free": bool(free),
        })


MODELS = read_models()
SMALL_MODEL = text("LLM_SMALL_MODEL")


def find_model(key):
    for model in MODELS:
        if model["key"] == key or model["id"] == key:
            return model
    if len(MODELS) > 0:
        return MODELS[0]
    return None


def small_model():
    if SMALL_MODEL:
        found = find_model(SMALL_MODEL)
        if found:
            return found
    return find_model("")


VENDORS = [
    ["anthropic", "Claude", ["claude", "anthropic/"]],
    ["openai", "OpenAI", ["gpt", "openai/", "chatgpt", "codex", "davinci"]],
    ["google", "Gemini", ["gemini", "gemma", "google/", "palm"]],
    ["deepseek", "DeepSeek", ["deepseek"]],
    ["xai", "Grok", ["grok", "x-ai/", "xai/"]],
    ["qwen", "Qwen", ["qwen", "qwq", "alibaba/"]],
    ["meta", "Llama", ["llama", "meta-llama/", "meta/"]],
    ["mistral", "Mistral", ["mistral", "mixtral", "codestral", "devstral", "magistral", "ministral", "pixtral"]],
    ["moonshot", "Kimi", ["kimi", "moonshot"]],
    ["zhipu", "GLM", ["glm", "z-ai/", "zhipu", "thudm/"]],
    ["minimax", "MiniMax", ["minimax"]],
    ["nvidia", "NVIDIA", ["nemotron", "nvidia/"]],
    ["microsoft", "Phi", ["phi-", "microsoft/"]],
    ["cohere", "Cohere", ["command-r", "command-a", "cohere/"]],
    ["amazon", "Amazon Nova", ["nova-", "amazon/"]],
]


def vendor_of(model_id):
    name = str(model_id).lower()
    base = name.split("/")[-1]
    for start in ["o1", "o3", "o4"]:
        if base == start or base.startswith(start + "-"):
            return "openai", "OpenAI"
    for item in VENDORS:
        for word in item[2]:
            if word in name:
                return item[0], item[1]
    return "other", "Other models"


def public_models():
    result = []
    for model in MODELS:
        vendor, vendor_label = vendor_of(model["id"])
        item = {"key": model["key"], "label": model["label"], "vision": model["vision"], "context": model["context"], "vendor": vendor, "vendor_label": vendor_label}
        try:
            from app.agent import availability
            item.update(availability.public(model["key"]))
        except Exception:
            item["available"] = True
        result.append(item)
    return result


def make_dirs():
    for folder in [DATA_DIR, WORKSPACES_DIR, CHECKPOINTS_DIR, TOOLS_DIR]:
        folder.mkdir(parents=True, exist_ok=True)

FAILOVER = flag("MODEL_FAILOVER", True)

MYSQL_HOST = text("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = number("MYSQL_PORT", 3306)
MYSQL_USER = text("MYSQL_USER", "forkwise")
MYSQL_PASSWORD = text("MYSQL_PASSWORD")
MYSQL_DATABASE = text("MYSQL_DATABASE")

GOOGLE_CLIENT_ID = text("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = text("GOOGLE_CLIENT_SECRET")

NOWPAYMENTS_API_KEY = text("NOWPAYMENTS_API_KEY")
NOWPAYMENTS_IPN_SECRET = text("NOWPAYMENTS_IPN_SECRET")
# Card payments through Lemon Squeezy (merchant of record, hosted checkout). Card numbers never reach this server.
LEMONSQUEEZY_API_KEY = text("LEMONSQUEEZY_API_KEY")
LEMONSQUEEZY_STORE_ID = text("LEMONSQUEEZY_STORE_ID")
LEMONSQUEEZY_WEBHOOK_SECRET = text("LEMONSQUEEZY_WEBHOOK_SECRET")
# Variant ids per plan and period, for example: pro_month=123,pro_year=124,premium_month=125,premium_year=126
LEMONSQUEEZY_VARIANTS = dict(item.split("=", 1) for item in text("LEMONSQUEEZY_VARIANTS").replace(" ", "").split(",") if "=" in item)


def cloudflare_credentials():
    account = text("CF_ACCOUNT_ID")
    token = text("CF_API_TOKEN")
    if account and token:
        return account, token
    for model in MODELS:
        found = re.search(r"accounts/([0-9a-f]{32})/ai", model["url"])
        if found and model["api_key"]:
            return found.group(1), model["api_key"]
    return "", ""

# Video rendering: "auto" (default) renders inside the agent's own sandbox and uses the user's Modal account too when
# they connected one (Settings > Video rendering); "local" only the sandbox; "cloud" only Modal; "off" disables it.
VIDEO_RENDER = text("VIDEO_RENDER", "auto").strip().lower()
MODAL_VIDEO_APP = text("MODAL_VIDEO_APP", "forkwise-video")
