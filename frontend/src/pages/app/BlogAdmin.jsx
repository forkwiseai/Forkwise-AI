import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { Link, Navigate, useNavigate, useParams } from "react-router-dom"
import { EditorContent, useEditor } from "@tiptap/react"
import { BubbleMenu, FloatingMenu } from "@tiptap/react/menus"
import StarterKit from "@tiptap/starter-kit"
import Image from "@tiptap/extension-image"
import { Placeholder } from "@tiptap/extensions"
import { Markdown } from "@tiptap/markdown"
import {
  ArrowLeft, Bold, Code, Code2, ExternalLink, Eye, Heading2, Heading3, ImagePlus, Italic, Link2, List, ListOrdered, Minus,
  Newspaper, Plus, Quote, Sparkles, Strikethrough, Trash2, Upload, Wand2, X,
} from "lucide-react"
import { api } from "../../lib/api"
import { useStore } from "../../lib/store"
import { BUILT_IN_POSTS, postDate } from "../../lib/blog"
import { Badge, Button, Empty, Input, PageHeader, Segmented, Skeleton, Spinner, Textarea, useConfirm } from "../../dash/kit"

// The blog studio: admins write, design and publish posts for forkwiseai.com/blog.

const ACCENTS = ["#16a34a", "#6d5cf5", "#e11d48", "#f59e0b", "#0ea5e9", "#111827"]
const LAYOUTS = [
  { value: "classic", label: "Classic", text: "Title, then the cover" },
  { value: "wide", label: "Full-bleed", text: "Title over a big photo" },
  { value: "magazine", label: "Magazine", text: "Photo beside the title" },
]
const FONTS = [{ value: "sans", label: "Sans" }, { value: "serif", label: "Serif" }, { value: "display", label: "Display" }]
const TAGS = ["Product", "Guide", "Engineering", "Company", "Release", "Browser", "Tutorial"]
const EMPTY = { title: "", slug: "", summary: "", body: "", tag: "Product", cover: "", cover_alt: "", design: { layout: "classic", font: "sans", focus: 50 }, status: "draft", lang: "en", author_name: "" }

function slugOf(text) {
  return String(text || "").toLowerCase().replace(/[^\p{L}\p{N}\s-]/gu, "").trim().replace(/[\s_]+/g, "-").replace(/-+/g, "-").slice(0, 120)
}

// Empty paragraphs at the end come out as &nbsp; lines; they are not content.
function cleanMarkdown(text) {
  return String(text || "").replace(/(\s*&nbsp;\s*)+$/g, "").replace(/\n{3,}/g, "\n\n").trim()
}

function Gate({ children }) {
  const { user } = useStore()
  if (!user) return null
  if (!user.is_admin) return <Navigate to="/app" replace />
  return children
}

export function BlogAdmin() {
  return <Gate><BlogList /></Gate>
}

export function BlogEditorPage() {
  return <Gate><BlogEditor /></Gate>
}

function BlogList() {
  const navigate = useNavigate()
  const { toast } = useStore()
  const [posts, setPosts] = useState(null)
  const [busy, setBusy] = useState("")

  const load = useCallback(() => api.get("/api/blog?drafts=1").then((data) => setPosts(data.posts || [])).catch((problem) => { toast(problem.message, "error"); setPosts([]) }), [toast])
  useEffect(() => { load() }, [load])

  const missing = useMemo(() => (posts || []).filter((post) => !post.cover), [posts])
  const unimported = useMemo(() => BUILT_IN_POSTS.filter((post) => !(posts || []).some((item) => item.slug === post.slug)), [posts])

  async function create() {
    setBusy("new")
    try {
      const data = await api.post("/api/admin/blog", { ...EMPTY, title: "Untitled post" })
      navigate("/app/blog/" + data.post.id)
    } catch (problem) {
      toast(problem.message, "error")
      setBusy("")
    }
  }

  async function importPosts() {
    setBusy("import")
    try {
      const data = await api.post("/api/admin/blog/import", { posts: BUILT_IN_POSTS })
      toast(data.added + " posts imported. They can now be edited and get covers.", "ok")
      await load()
    } catch (problem) {
      toast(problem.message, "error")
    }
    setBusy("")
  }

  async function coverAll() {
    setBusy("covers")
    let made = 0
    for (const post of missing) {
      try {
        await api.post("/api/admin/blog/" + post.id + "/cover", {})
        made = made + 1
        await load()
      } catch (problem) {
        toast(post.title + ": " + problem.message, "error")
      }
    }
    toast(made + " cover" + (made === 1 ? "" : "s") + " made", made ? "ok" : "error")
    setBusy("")
  }

  return (
    <div className="fw-page">
      <PageHeader title="Blog" description="Write, design and publish posts for forkwiseai.com/blog."
        actions={<>
          <Button variant="secondary" icon={ExternalLink} onClick={() => window.open("/blog", "_blank")}>View blog</Button>
          <Button variant="primary" icon={Plus} loading={busy === "new"} onClick={create}>New post</Button>
        </>} />
      {(unimported.length > 0 || missing.length > 0) && posts && (
        <div className="fw-bl-hints">
          {unimported.length > 0 && (
            <div className="fw-bl-hint"><Newspaper size={16} /><span>{unimported.length} posts that ship with the website are not editable yet. Import them to edit them and give them covers.</span>
              <Button size="sm" variant="secondary" loading={busy === "import"} onClick={importPosts}>Import</Button></div>
          )}
          {missing.length > 0 && (
            <div className="fw-bl-hint"><Sparkles size={16} /><span>{missing.length} posts have no cover photo yet.</span>
              <Button size="sm" variant="secondary" icon={Wand2} loading={busy === "covers"} onClick={coverAll}>Make covers with AI</Button></div>
          )}
        </div>
      )}
      {!posts && <Skeleton lines={6} />}
      {posts && posts.length === 0 && <Empty icon={Newspaper} title="No posts yet" text="Write the first one, or import the posts that ship with the website." action={<Button variant="primary" icon={Plus} onClick={create}>New post</Button>} />}
      <div className="fw-bl-grid">
        {(posts || []).map((post) => (
          <Link key={post.id} to={"/app/blog/" + post.id} className="fw-bl-card" style={post.design && post.design.accent ? { "--accent-post": post.design.accent } : undefined}>
            <div className="fw-bl-cover">{post.cover ? <img src={post.cover} alt="" loading="lazy" style={{ objectPosition: "50% " + ((post.design && post.design.focus) ?? 50) + "%" }} /> : <span><ImagePlus size={22} /></span>}</div>
            <div className="fw-bl-body">
              <div className="fw-bl-meta"><Badge tone={post.status === "published" ? "brand" : "neutral"}>{post.status === "published" ? "Published" : "Draft"}</Badge><span>{post.tag}</span><span>{postDate(post)}</span></div>
              <strong dir="auto">{post.title}</strong>
              {post.summary && <p dir="auto">{post.summary}</p>}
            </div>
          </Link>
        ))}
      </div>
    </div>
  )
}

function ToolButton({ icon: Icon, label, active, onClick }) {
  return (
    <button type="button" className={"fw-ed-tool" + (active ? " is-on" : "")} title={label} aria-label={label} aria-pressed={Boolean(active)} onMouseDown={(event) => event.preventDefault()} onClick={onClick}>
      <Icon size={15} />
    </button>
  )
}

const BLOCKS = [
  { icon: Heading2, label: "Heading", run: (e) => e.chain().focus().toggleHeading({ level: 2 }).run() },
  { icon: Heading3, label: "Subheading", run: (e) => e.chain().focus().toggleHeading({ level: 3 }).run() },
  { icon: List, label: "Bulleted list", run: (e) => e.chain().focus().toggleBulletList().run() },
  { icon: ListOrdered, label: "Numbered list", run: (e) => e.chain().focus().toggleOrderedList().run() },
  { icon: Quote, label: "Quote", run: (e) => e.chain().focus().toggleBlockquote().run() },
  { icon: Code2, label: "Code block", run: (e) => e.chain().focus().toggleCodeBlock().run() },
  { icon: Minus, label: "Divider", run: (e) => e.chain().focus().setHorizontalRule().run() },
]

function BlogEditor() {
  const { postId } = useParams()
  const navigate = useNavigate()
  const { toast } = useStore()
  const confirm = useConfirm()
  const [post, setPost] = useState(null)
  const [saved, setSaved] = useState("saved")
  const [busy, setBusy] = useState("")
  const [prompt, setPrompt] = useState("")
  const fileRef = useRef(null)
  const inlineRef = useRef(null)
  const timer = useRef(null)
  const latest = useRef(null)

  const editor = useEditor({
    extensions: [
      StarterKit.configure({ heading: { levels: [2, 3] }, link: { openOnClick: false, autolink: true } }),
      Image.configure({ allowBase64: false }),
      Placeholder.configure({ placeholder: ({ editor: current, node }) => (node.type.name === "heading" ? "Heading" : current.isEmpty ? "Write your story… an empty line shows the block menu, selected text shows formatting" : "") }),
      Markdown,
    ],
    content: "",
    editorProps: { attributes: { class: "fw-ed-prose prose" } },
    onUpdate: ({ editor: current }) => change({ body: cleanMarkdown(current.getMarkdown()) }),
  })

  useEffect(() => {
    let live = true
    api.get("/api/admin/blog/" + postId).then((data) => {
      if (!live) return
      setPost(data.post)
      latest.current = data.post
    }).catch((problem) => { toast(problem.message, "error"); navigate("/app/blog") })
    return () => { live = false }
  }, [postId])

  useEffect(() => {
    if (editor && post && !editor.__loaded) {
      editor.commands.setContent(post.body || "", { contentType: "markdown", emitUpdate: false })
      editor.__loaded = true
    }
  }, [editor, post])

  const persist = useCallback(async () => {
    const current = latest.current
    if (!current) return
    setSaved("saving")
    try {
      const data = await api.patch("/api/admin/blog/" + current.id, current)
      latest.current = { ...latest.current, slug: data.post.slug, published_at: data.post.published_at, minutes: data.post.minutes }
      setPost((value) => ({ ...value, slug: data.post.slug, published_at: data.post.published_at, minutes: data.post.minutes }))
      setSaved("saved")
    } catch (problem) {
      setSaved("error")
      toast(problem.message, "error")
    }
  }, [toast])

  function change(patch) {
    // Build the next post from the ref, not inside a state updater, so a save right after sees it.
    const value = latest.current || {}
    const next = { ...value, ...patch, design: { ...(value.design || {}), ...(patch.design || {}) } }
    if (patch.title !== undefined && !value.published_at && (!value.slug || /^untitled-post(-\d+)?$/.test(value.slug) || value.slug === slugOf(value.title))) {
      next.slug = slugOf(patch.title)
    }
    latest.current = next
    setPost(next)
    setSaved("dirty")
    clearTimeout(timer.current)
    timer.current = setTimeout(persist, 1200)
  }

  useEffect(() => {
    function key(event) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
        event.preventDefault()
        clearTimeout(timer.current)
        persist()
      }
    }
    window.addEventListener("keydown", key)
    return () => { window.removeEventListener("keydown", key); clearTimeout(timer.current) }
  }, [persist])

  async function upload(file, inline) {
    if (!file) return
    const form = new FormData()
    form.append("file", file)
    setBusy(inline ? "inline" : "upload")
    try {
      const data = await api.post("/api/admin/blog/upload", form)
      if (inline) editor.chain().focus().setImage({ src: data.url, alt: file.name.replace(/\.[^.]+$/, "") }).run()
      else change({ cover: data.url, cover_alt: post.cover_alt || post.title })
    } catch (problem) {
      toast(problem.message, "error")
    }
    setBusy("")
  }

  async function generate() {
    clearTimeout(timer.current)
    await persist()
    setBusy("generate")
    try {
      const data = await api.post("/api/admin/blog/" + post.id + "/cover", { prompt })
      change({ cover: data.url })
      toast("New cover made", "ok")
    } catch (problem) {
      toast(problem.message, "error")
    }
    setBusy("")
  }

  function setLink() {
    const previous = editor.getAttributes("link").href || ""
    const url = window.prompt("Link address", previous)
    if (url === null) return
    if (url === "") editor.chain().focus().unsetLink().run()
    else editor.chain().focus().extendMarkRange("link").setLink({ href: url }).run()
  }

  async function publish(status) {
    change({ status })
    clearTimeout(timer.current)
    await persist()
    toast(status === "published" ? "Published on forkwiseai.com/blog" : "Moved back to drafts", "ok")
  }

  async function remove() {
    const yes = await confirm({ title: "Delete this post?", text: "It disappears from the blog. This cannot be undone.", confirmLabel: "Delete", danger: true })
    if (!yes) return
    await api.del("/api/admin/blog/" + post.id)
    navigate("/app/blog")
  }

  if (!post) return <div className="fw-page"><Skeleton lines={8} /></div>
  const design = post.design || {}
  const rtl = post.lang === "fa" || post.lang === "ar"
  const words = (post.body || "").split(/\s+/).filter(Boolean).length

  return (
    <div className="fw-ed" style={{ "--post-accent": design.accent || "var(--accent)" }}>
      <div className="fw-ed-top">
        <Link to="/app/blog" className="fw-ed-back"><ArrowLeft size={15} />Blog</Link>
        <span className={"fw-ed-saved is-" + saved}>{saved === "saving" ? "Saving…" : saved === "dirty" ? "Unsaved changes" : saved === "error" ? "Not saved" : "Saved"}</span>
        <span className="fw-ed-count">{words} words · {Math.max(1, Math.round(words / 220))} min read</span>
        <span className="fw-ed-spacer" />
        <Button size="sm" variant="ghost" icon={Eye} onClick={() => window.open("/blog/" + post.slug, "_blank")}>Preview</Button>
        {post.status === "published"
          ? <Button size="sm" variant="secondary" onClick={() => publish("draft")}>Unpublish</Button>
          : <Button size="sm" variant="primary" onClick={() => publish("published")}>Publish</Button>}
      </div>

      <div className="fw-ed-body">
        <div className="fw-ed-canvas" dir={rtl ? "rtl" : "ltr"} lang={post.lang}>
          <div className={"fw-ed-cover" + (post.cover ? " has-cover" : "")}>
            {post.cover && <img src={post.cover} alt={post.cover_alt || ""} style={{ objectPosition: "50% " + (design.focus ?? 50) + "%" }} />}
            {busy === "generate" && <div className="fw-ed-cover-busy"><Spinner size={22} /><span>Making a cover photo… this takes up to a minute</span></div>}
            <div className="fw-ed-cover-actions" dir="ltr">
              <button type="button" onClick={() => fileRef.current && fileRef.current.click()} disabled={Boolean(busy)}><Upload size={14} />{post.cover ? "Replace" : "Upload cover"}</button>
              <button type="button" onClick={generate} disabled={Boolean(busy)}><Wand2 size={14} />{post.cover ? "New AI cover" : "Make with AI"}</button>
              {post.cover && <button type="button" onClick={() => change({ cover: "" })} disabled={Boolean(busy)} aria-label="Remove cover"><X size={14} /></button>}
            </div>
            <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif,image/avif" hidden onChange={(event) => { upload(event.target.files[0], false); event.target.value = "" }} />
          </div>

          <div className="fw-ed-tagline"><span className="fw-ed-tag">{post.tag}</span></div>
          <textarea className={"fw-ed-title font-" + (design.font || "sans")} dir="auto" rows={1} placeholder="Title" value={post.title}
            onChange={(event) => change({ title: event.target.value })} onInput={(event) => { event.target.style.height = "auto"; event.target.style.height = event.target.scrollHeight + "px" }} />
          <textarea className="fw-ed-summary" dir="auto" rows={2} placeholder="A one or two sentence summary, shown on the blog page and in search results" value={post.summary}
            onChange={(event) => change({ summary: event.target.value })} />

          {editor && (
            <BubbleMenu editor={editor} className="fw-ed-bubble">
              <ToolButton icon={Bold} label="Bold" active={editor.isActive("bold")} onClick={() => editor.chain().focus().toggleBold().run()} />
              <ToolButton icon={Italic} label="Italic" active={editor.isActive("italic")} onClick={() => editor.chain().focus().toggleItalic().run()} />
              <ToolButton icon={Strikethrough} label="Strikethrough" active={editor.isActive("strike")} onClick={() => editor.chain().focus().toggleStrike().run()} />
              <ToolButton icon={Code} label="Inline code" active={editor.isActive("code")} onClick={() => editor.chain().focus().toggleCode().run()} />
              <ToolButton icon={Link2} label="Link" active={editor.isActive("link")} onClick={setLink} />
              <span className="fw-ed-sep" />
              <ToolButton icon={Heading2} label="Heading" active={editor.isActive("heading", { level: 2 })} onClick={() => editor.chain().focus().toggleHeading({ level: 2 }).run()} />
              <ToolButton icon={Heading3} label="Subheading" active={editor.isActive("heading", { level: 3 })} onClick={() => editor.chain().focus().toggleHeading({ level: 3 }).run()} />
              <ToolButton icon={Quote} label="Quote" active={editor.isActive("blockquote")} onClick={() => editor.chain().focus().toggleBlockquote().run()} />
            </BubbleMenu>
          )}
          {editor && (
            <FloatingMenu editor={editor} className="fw-ed-float">
              {BLOCKS.map((block) => <ToolButton key={block.label} icon={block.icon} label={block.label} onClick={() => block.run(editor)} />)}
              <ToolButton icon={ImagePlus} label="Image" onClick={() => inlineRef.current && inlineRef.current.click()} />
            </FloatingMenu>
          )}
          <input ref={inlineRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif,image/avif" hidden onChange={(event) => { upload(event.target.files[0], true); event.target.value = "" }} />
          <EditorContent editor={editor} className={"fw-ed-content font-" + (design.font || "sans")} />
          {busy === "inline" && <div className="fw-ed-uploading"><Spinner size={14} /> Uploading image…</div>}
        </div>

        <aside className="fw-ed-side">
          <section>
            <h4>Cover</h4>
            <label className="fw-ed-label">Describe the photo for AI <span>(optional)</span></label>
            <Textarea rows={3} dir="auto" value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="e.g. a developer at a night desk with two monitors, warm city lights" />
            <Button size="sm" variant="secondary" icon={Wand2} loading={busy === "generate"} onClick={generate} className="fw-ed-wide">Make cover with AI</Button>
            {post.cover && (
              <>
                <label className="fw-ed-label">Focus point <span>{design.focus ?? 50}%</span></label>
                <input type="range" min="0" max="100" value={design.focus ?? 50} onChange={(event) => change({ design: { focus: Number(event.target.value) } })} className="fw-ed-range" />
                <label className="fw-ed-check"><input type="checkbox" checked={Boolean(design.dark_cover)} onChange={(event) => change({ design: { dark_cover: event.target.checked } })} />Darken the bottom of the photo</label>
                <label className="fw-ed-label">Alt text</label>
                <Input dir="auto" value={post.cover_alt} onChange={(event) => change({ cover_alt: event.target.value })} placeholder="What the photo shows" />
              </>
            )}
          </section>

          <section>
            <h4>Design</h4>
            <label className="fw-ed-label">Layout</label>
            <div className="fw-ed-layouts">
              {LAYOUTS.map((item) => (
                <button type="button" key={item.value} className={"fw-ed-layout lay-" + item.value + ((design.layout || "classic") === item.value ? " is-on" : "")} onClick={() => change({ design: { layout: item.value } })}>
                  <span className="mini"><i /><b /><em /></span>
                  <strong>{item.label}</strong><small>{item.text}</small>
                </button>
              ))}
            </div>
            <label className="fw-ed-label">Title font</label>
            <Segmented size="sm" value={design.font || "sans"} onChange={(value) => change({ design: { font: value } })} options={FONTS} />
            <label className="fw-ed-label">Accent colour</label>
            <div className="fw-ed-swatches">
              {ACCENTS.map((color) => <button type="button" key={color} aria-label={"Accent " + color} className={"fw-ed-swatch" + (design.accent === color ? " is-on" : "")} style={{ background: color }} onClick={() => change({ design: { accent: color } })} />)}
              <label className="fw-ed-swatch fw-ed-custom" title="Pick any colour"><input type="color" value={design.accent || "#16a34a"} onChange={(event) => change({ design: { accent: event.target.value } })} /></label>
            </div>
          </section>

          <section>
            <h4>Post</h4>
            <label className="fw-ed-label">Category</label>
            <Input value={post.tag} onChange={(event) => change({ tag: event.target.value })} list="fw-ed-tags" />
            <datalist id="fw-ed-tags">{TAGS.map((tag) => <option key={tag} value={tag} />)}</datalist>
            <label className="fw-ed-label">Address</label>
            <div className="fw-ed-slug"><span>/blog/</span><Input value={post.slug} onChange={(event) => change({ slug: event.target.value })} /></div>
            <label className="fw-ed-label">Author</label>
            <Input dir="auto" value={post.author_name} onChange={(event) => change({ author_name: event.target.value })} />
            <label className="fw-ed-label">Status</label>
            <div className="fw-ed-status"><Badge tone={post.status === "published" ? "brand" : "neutral"}>{post.status === "published" ? "Published " + postDate(post) : "Draft"}</Badge></div>
          </section>

          <section className="fw-ed-danger">
            <Button size="sm" variant="ghost" icon={Trash2} onClick={remove}>Delete post</Button>
          </section>
        </aside>
      </div>
    </div>
  )
}

