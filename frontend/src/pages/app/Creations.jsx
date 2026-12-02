import { useEffect, useMemo, useState } from "react"
import { Link } from "react-router-dom"
import { Download, ExternalLink, FileSpreadsheet, FileText, Globe, Library, Presentation, Search, X } from "lucide-react"
import { api, apiUrl } from "../../lib/api"
import { Empty, IconButton, Input, PageHeader, Segmented, Skeleton } from "../../dash/kit"

// Everything Forkwise made across all chats: sites, documents, images and videos, newest first.
const TABS = [
  { value: "", label: "All" },
  { value: "site", label: "Sites" },
  { value: "document", label: "Documents" },
  { value: "image", label: "Images" },
  { value: "video", label: "Videos" },
]

function raw(item, download) {
  return apiUrl("/api/ws/" + item.wid + "/raw?path=" + encodeURIComponent(item.path) + (download ? "&download=1" : ""))
}

function ago(seconds) {
  const diff = Date.now() / 1000 - seconds
  if (diff < 3600) return Math.max(1, Math.floor(diff / 60)) + "m ago"
  if (diff < 86400) return Math.floor(diff / 3600) + "h ago"
  return Math.floor(diff / 86400) + "d ago"
}

function size(bytes) {
  if (bytes > 1024 * 1024) return (bytes / 1024 / 1024).toFixed(1) + " MB"
  return Math.max(1, Math.round(bytes / 1024)) + " KB"
}

function DocIcon({ item }) {
  const lower = item.path.toLowerCase()
  if (lower.endsWith(".pptx")) return <Presentation size={28} />
  if (lower.endsWith(".xlsx") || lower.endsWith(".csv")) return <FileSpreadsheet size={28} />
  return <FileText size={28} />
}

function Thumb({ item }) {
  if (item.kind === "image") return <img src={raw(item)} alt="" loading="lazy" />
  if (item.kind === "video") return <video src={raw(item) + "#t=0.8"} muted preload="metadata" playsInline />
  if (item.kind === "site") return <span className="fw-cr-glyph"><Globe size={28} /></span>
  return <span className="fw-cr-glyph"><DocIcon item={item} /></span>
}

export function Creations() {
  const [data, setData] = useState(null)
  const [kind, setKind] = useState("")
  const [query, setQuery] = useState("")
  const [open, setOpen] = useState(null)

  useEffect(() => {
    let live = true
    api.get("/api/creations").then((result) => { if (live) setData(result) }).catch(() => { if (live) setData({ items: [], counts: {} }) })
    return () => { live = false }
  }, [])

  useEffect(() => {
    if (!open) return undefined
    function key(event) { if (event.key === "Escape") setOpen(null) }
    window.addEventListener("keydown", key)
    return () => window.removeEventListener("keydown", key)
  }, [open])

  const shown = useMemo(() => {
    if (!data) return []
    const needle = query.trim().toLowerCase()
    return data.items.filter((item) => (!kind || item.kind === kind) && (!needle || (item.name + " " + item.chat_title + " " + item.path).toLowerCase().includes(needle)))
  }, [data, kind, query])

  const counts = (data && data.counts) || {}
  const total = data ? data.items.length : 0

  return (
    <div className="fw-page">
      <PageHeader title="Creations" description="Every site, document, image and video Forkwise made for you, from all your chats." />
      {!data && <Skeleton lines={6} />}
      {data && total === 0 && (
        <Empty icon={Library} title="Nothing here yet" text="When Forkwise builds a site, writes a deck or makes an image or video, it shows up here, linked to the chat it came from." action={<Link className="fw-btn fw-btn-primary fw-btn-md" to="/app">Start a chat</Link>} />
      )}
      {data && total > 0 && (
        <>
          <div className="fw-toolbar fw-cr-toolbar">
            <Segmented size="sm" value={kind} onChange={setKind} options={TABS.map((tab) => ({ value: tab.value, label: tab.label + (tab.value ? (counts[tab.value] ? " " + counts[tab.value] : "") : " " + total) }))} />
            <Input icon={Search} placeholder="Search by name or chat" value={query} onChange={(event) => setQuery(event.target.value)} style={{ maxWidth: 280 }} dir="auto" />
          </div>
          {shown.length === 0 && <p className="fw-cr-none">Nothing matches.</p>}
          <div className="fw-cr-grid">
            {shown.map((item) => (
              <article key={item.wid + item.path} className={"fw-cr-card is-" + item.kind}>
                <div className="fw-cr-thumb">
                  <Thumb item={item} />
                  {(item.kind === "image" || item.kind === "video") && <button type="button" className="fw-cr-open" onClick={() => setOpen(item)} aria-label={"Open " + item.name} />}
                </div>
                <div className="fw-cr-body">
                  <strong dir="auto" title={item.path}>{item.name}</strong>
                  <span className="fw-cr-meta">{ago(item.modified)} · {item.kind === "site" ? "site" : size(item.size)}</span>
                  <div className="fw-cr-actions">
                    <Link to={"/app/c/" + item.chat_id} className="fw-cr-chat" dir="auto" title={item.chat_title}><ExternalLink size={13} />{item.chat_title}</Link>
                    {item.kind !== "site" && <a className="fw-cr-dl" href={raw(item, true)} aria-label={"Download " + item.name} title="Download"><Download size={14} /></a>}
                  </div>
                </div>
              </article>
            ))}
          </div>
        </>
      )}
      {open && (
        <div className="fw-cr-viewer" role="dialog" aria-modal="true" aria-label={open.name} onClick={() => setOpen(null)}>
          <div className="fw-cr-viewer-inner" onClick={(event) => event.stopPropagation()}>
            {open.kind === "image" ? <img src={raw(open)} alt={open.name} /> : <video src={raw(open)} controls autoPlay />}
            <div className="fw-cr-viewer-bar">
              <span dir="auto">{open.name}</span>
              <a href={raw(open, true)} className="fw-cr-dl" title="Download"><Download size={15} /></a>
              <IconButton icon={X} label="Close" onClick={() => setOpen(null)} />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

