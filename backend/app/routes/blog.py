"""The blog: posts written in the app by admins, read by everyone on forkwiseai.com/blog.

Posts are Markdown (the site already renders it) plus a small design record per post: accent colour, layout, title
font and cover position. Covers are uploaded or made with the same image services the agent uses. The posts that
shipped inside the website can be imported once, so they become editable and can get real covers."""
import re
import secrets
import time

from fastapi import HTTPException, Request, UploadFile, File
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import config, db
from app.routes.auth import admin_user, user_from_token, COOKIE

MEDIA_DIR = config.DATA_DIR / "blog"
MEDIA_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif", "image/avif": ".avif"}
MAX_MEDIA = 8 * 1024 * 1024
LAYOUTS = ("classic", "wide", "magazine")
FONTS = ("sans", "serif", "display")
STATUSES = ("draft", "published")
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
WORDS_PER_MINUTE = 220


class PostBody(BaseModel):
    title: str = Field(default="", max_length=300)
    slug: str = Field(default="", max_length=160)
    summary: str = Field(default="", max_length=600)
    body: str = Field(default="", max_length=300000)
    tag: str = Field(default="Product", max_length=60)
    cover: str = Field(default="", max_length=500)
    cover_alt: str = Field(default="", max_length=300)
    design: dict = {}
    status: str = "draft"
    lang: str = "en"
    author_name: str = Field(default="", max_length=120)
    published_at: float = 0


class CoverBody(BaseModel):
    prompt: str = Field(default="", max_length=1200)


class ImportBody(BaseModel):
    posts: list[dict] = []


def slugify(text):
    text = re.sub(r"[^\w\s-]", "", str(text or "").lower(), flags=re.U)
    text = re.sub(r"[\s_]+", "-", text).strip("-")
    return text[:120] or "post-" + secrets.token_hex(3)


def clean_design(design):
    design = design if isinstance(design, dict) else {}
    out = {}
    if COLOR.match(str(design.get("accent") or "")):
        out["accent"] = design["accent"]
    if design.get("layout") in LAYOUTS:
        out["layout"] = design["layout"]
    if design.get("font") in FONTS:
        out["font"] = design["font"]
    try:
        out["focus"] = max(0, min(100, int(design.get("focus", 50))))
    except (TypeError, ValueError):
        out["focus"] = 50
    out["dark_cover"] = bool(design.get("dark_cover", False))
    return out


def minutes(body):
    words = len(re.findall(r"\w+", body or "", flags=re.U))
    return max(1, round(words / WORDS_PER_MINUTE))


def public(row, full=False):
    data = {
        "id": row["id"], "slug": row["slug"], "title": row["title"], "summary": row["summary"], "tag": row["tag"],
        "cover": row["cover"], "cover_alt": row["cover_alt"], "design": db.load_json(row["design"], {}),
        "status": row["status"], "lang": row["lang"], "author_name": row["author_name"],
        "published_at": row["published_at"], "updated_at": row["updated_at"], "minutes": minutes(row["body"]),
    }
    if full:
        data["body"] = row["body"]
    return data


def viewer_is_admin(request):
    try:
        user = user_from_token(request.cookies.get(COOKIE))
    except Exception:
        user = None
    return bool(user and user.get("is_admin"))


def unique_slug(slug, own_id=""):
    base = slugify(slug)
    candidate = base
    number = 2
    while True:
        row = db.one_row("SELECT id FROM blog_posts WHERE slug = ?", (candidate,))
        if row is None or row["id"] == own_id:
            return candidate
        candidate = base + "-" + str(number)
        number = number + 1


# ---- public -------------------------------------------------------------------------------------------------

def list_posts(request: Request, drafts: int = 0):
    show_drafts = drafts and viewer_is_admin(request)
    if show_drafts:
        rows = db.all_rows("SELECT * FROM blog_posts ORDER BY CASE WHEN status = 'draft' THEN 0 ELSE 1 END, published_at DESC, updated_at DESC")
    else:
        rows = db.all_rows("SELECT * FROM blog_posts WHERE status = 'published' AND published_at <= ? ORDER BY published_at DESC", (time.time(),))
    return {"posts": [public(row) for row in rows]}


def read_post(slug: str, request: Request):
    row = db.one_row("SELECT * FROM blog_posts WHERE slug = ?", (slug,))
    if row is None or (row["status"] != "published" and not viewer_is_admin(request)):
        raise HTTPException(status_code=404, detail="Post not found.")
    return {"post": public(row, full=True)}


def media(name: str):
    if not re.match(r"^[a-z0-9_-]+\.(png|jpg|webp|gif|avif)$", name):
        raise HTTPException(status_code=404, detail="Not found.")
    path = MEDIA_DIR / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not found.")
    response = FileResponse(str(path))
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


# ---- admin --------------------------------------------------------------------------------------------------

def save(row_id, body, admin):
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Give the post a title.")
    status = body.status if body.status in STATUSES else "draft"
    lang = "en"  # the public blog is English only
    now = time.time()
    existing = db.one_row("SELECT * FROM blog_posts WHERE id = ?", (row_id,)) if row_id else None
    published_at = body.published_at or (existing["published_at"] if existing else 0)
    if status == "published" and not published_at:
        published_at = now
    values = {
        "slug": unique_slug(body.slug or title, row_id or ""), "title": title, "summary": body.summary.strip(), "body": body.body,
        "tag": body.tag.strip() or "Product", "cover": body.cover.strip(), "cover_alt": body.cover_alt.strip(),
        "design": db.dump_json(clean_design(body.design)), "status": status, "lang": lang,
        "author_name": body.author_name.strip() or admin.get("name") or "Forkwise team", "published_at": published_at, "updated_at": now,
    }
    if existing:
        db.update("blog_posts", "id", row_id, values)
        return row_id
    new_id = db.new_id("bp_")
    values.update({"id": new_id, "author_id": admin["id"], "created_at": now})
    db.insert("blog_posts", values)
    return new_id


def admin_get(post_id: str, request: Request):
    admin_user(request)
    row = db.one_row("SELECT * FROM blog_posts WHERE id = ?", (post_id,))
    if row is None:
        raise HTTPException(status_code=404, detail="Post not found.")
    return {"post": public(row, full=True)}


def create(body: PostBody, request: Request):
    admin = admin_user(request)
    post_id = save("", body, admin)
    return admin_get(post_id, request)


def update(post_id: str, body: PostBody, request: Request):
    admin = admin_user(request)
    if db.one_row("SELECT id FROM blog_posts WHERE id = ?", (post_id,)) is None:
        raise HTTPException(status_code=404, detail="Post not found.")
    save(post_id, body, admin)
    return admin_get(post_id, request)


def remove(post_id: str, request: Request):
    admin_user(request)
    db.execute("DELETE FROM blog_posts WHERE id = ?", (post_id,))
    return {"ok": True}


def store(data, extension):
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    name = time.strftime("%Y%m%d") + "-" + secrets.token_hex(6) + extension
    (MEDIA_DIR / name).write_bytes(data)
    return config.API_URL.rstrip("/") + "/api/blog/media/" + name


async def upload(request: Request, file: UploadFile = File(...)):
    admin_user(request)
    extension = MEDIA_TYPES.get((file.content_type or "").lower())
    if extension is None:
        raise HTTPException(status_code=400, detail="Use a PNG, JPEG, WebP, GIF or AVIF image.")
    data = await file.read(MAX_MEDIA + 1)
    if len(data) > MAX_MEDIA:
        raise HTTPException(status_code=400, detail="Images can be up to 8 MB.")
    return {"url": store(data, extension)}


def cover_prompt(row, extra):
    """A photographic, editorial cover for the post: no text, no logos, no screenshots of an interface."""
    subject = (extra or "").strip() or (row["title"] + ". " + row["summary"])
    return ("Editorial cover photograph for a technology blog article about: " + subject[:700] + ". "
            "Real-world photographic scene, natural light, shallow depth of field, cinematic composition, rich but calm colours, "
            "high detail, 16:9. Absolutely no text or writing of any kind in any language or script (no English, Persian or Arabic letters, "
            "no numbers, no signs, no captions), no logos, no user interface, no watermark.")


async def generate_cover(post_id: str, body: CoverBody, request: Request):
    admin_user(request)
    row = db.one_row("SELECT * FROM blog_posts WHERE id = ?", (post_id,))
    if row is None:
        raise HTTPException(status_code=404, detail="Post not found.")
    from app.agent import tools
    order = [name.strip() for name in config.text("IMAGE_PROVIDERS", "cloudflare,openai,pollinations").split(",") if name.strip() in tools.IMAGE_PROVIDERS]
    prompt = cover_prompt(row, body.prompt)
    failures = []
    for name in order:
        try:
            data, why = await tools.IMAGE_PROVIDERS[name](prompt, 1344, 768)
        except Exception as problem:
            data, why = None, str(problem)[:160]
        if data and len(data) > 1000:
            url = store(data, ".jpg")
            db.update("blog_posts", "id", post_id, {"cover": url, "cover_alt": row["cover_alt"] or row["title"], "updated_at": time.time()})
            return {"url": url, "provider": name}
        failures.append(name + ": " + str(why))
    raise HTTPException(status_code=502, detail="No image service could make a cover right now (" + "; ".join(failures)[:300] + "). Try again, or upload an image.")


def import_posts(body: ImportBody, request: Request):
    """Copies the posts that shipped inside the website into the database, once. Existing slugs are left alone."""
    admin = admin_user(request)
    added = 0
    for item in body.posts[:100]:
        slug = slugify(item.get("slug") or item.get("title") or "")
        if not item.get("title") or db.one_row("SELECT id FROM blog_posts WHERE slug = ?", (slug,)):
            continue
        published = 0
        try:
            published = time.mktime(time.strptime(str(item.get("date") or ""), "%B %d, %Y"))
        except ValueError:
            published = time.time()
        save("", PostBody(title=str(item["title"])[:300], slug=slug, summary=str(item.get("summary") or "")[:600], body=str(item.get("body") or ""),
                          tag=str(item.get("tag") or "Product")[:60], status="published", published_at=published, author_name="Forkwise team"), admin)
        added = added + 1
    return {"added": added}


def register_routes(app):
    app.add_api_route("/api/blog", list_posts, methods=["GET"])
    app.add_api_route("/api/blog/media/{name}", media, methods=["GET"])
    app.add_api_route("/api/blog/posts/{slug}", read_post, methods=["GET"])
    app.add_api_route("/api/admin/blog", create, methods=["POST"])
    app.add_api_route("/api/admin/blog/upload", upload, methods=["POST"])
    app.add_api_route("/api/admin/blog/import", import_posts, methods=["POST"])
    app.add_api_route("/api/admin/blog/{post_id}", admin_get, methods=["GET"])
    app.add_api_route("/api/admin/blog/{post_id}", update, methods=["PATCH"])
    app.add_api_route("/api/admin/blog/{post_id}", remove, methods=["DELETE"])
    app.add_api_route("/api/admin/blog/{post_id}/cover", generate_cover, methods=["POST"])

