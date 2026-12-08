import { useEffect, useState } from "react"
import { Check, Copy, Globe, Plus, ShieldAlert, Trash2 } from "lucide-react"
import { api } from "../../../lib/api"
import { useStore } from "../../../lib/store"
import { Select, useConfirm } from "../../../dash/kit"

// Prove a domain is yours, plan its DNS records, and check how healthy it is. Forkwise never asks for a registrar password.
const PROVIDERS = [
  ["vercel", "Vercel"], ["netlify", "Netlify"], ["github-pages", "GitHub Pages"], ["cloudflare-pages", "Cloudflare Pages"], ["server", "My own server (IP)"], ["custom", "Other host (CNAME)"],
]
const TARGET_HINT = { vercel: "", netlify: "my-site.netlify.app", "github-pages": "your-user.github.io", "cloudflare-pages": "project.pages.dev", server: "203.0.113.10 (your server's IP)", custom: "app.your-host.com" }

function copy(text, toast) {
  if (navigator.clipboard) navigator.clipboard.writeText(text).then(() => toast("Copied", "ok"))
}

function Issues({ items }) {
  if (!items || items.length === 0) return <p className="fw-muted fw-small"><Check size={13} /> Nothing wrong found.</p>
  return items.map((item, index) => <p key={index} className={"fw-small " + (item.level === "error" ? "fw-text-danger" : "fw-muted")}><ShieldAlert size={13} /> {item.text}</p>)
}

function Plan({ domain }) {
  const { toast } = useStore()
  const [provider, setProvider] = useState("vercel")
  const [hosts, setHosts] = useState("@, www")
  const [target, setTarget] = useState("")
  const [plan, setPlan] = useState(null)

  async function make(event) {
    event.preventDefault()
    try {
      setPlan(await api.post("/api/domains/plan", { domain, provider, hosts: hosts.split(",").map((item) => item.trim()).filter(Boolean), target: target.trim() }))
    } catch (problem) {
      setPlan(null)
      toast(problem.message, "error")
    }
  }

  return (
    <div className="fw-domain-box">
      <h4>Records for a site or sub domain</h4>
      <form onSubmit={make} className="fw-form-grid">
        <Select value={provider} onChange={setProvider} options={PROVIDERS.map(([value, label]) => ({ value, label }))} width="100%" />
        <input className="fw-input" value={hosts} onChange={(event) => setHosts(event.target.value)} placeholder="@, www, app, blog" />
        <input className="fw-input" value={target} onChange={(event) => setTarget(event.target.value)} placeholder={TARGET_HINT[provider] || "Not needed"} />
        <div><button className="fw-btn fw-btn-ghost">Show records</button></div>
      </form>
      {plan && (
        <div className="fw-list" style={{ marginTop: 10 }}>
          {plan.records.map((item, index) => (
            <div key={index} className="fw-list-row">
              <div className="fw-meta fw-dns-record"><strong><span className="fw-dns-type">{item.type}</span>{item.name}</strong><code>{item.value}</code><span>TTL {item.ttl}</span></div>
              <button className="fw-iconbtn fw-iconbtn-sm" aria-label="Copy value" onClick={() => copy(item.value, toast)}><Copy size={14} /></button>
            </div>
          ))}
          {plan.notes.map((note) => <p key={note} className="fw-muted fw-small">{note}</p>)}
        </div>
      )}
    </div>
  )
}

function Row({ item, reload }) {
  const { toast } = useStore()
  const confirm = useConfirm()
  const [busy, setBusy] = useState("")
  const [report, setReport] = useState(null)
  const [open, setOpen] = useState(false)

  async function call(kind, path, label) {
    setBusy(kind)
    try {
      const data = await api.post(path, { domain: item.domain })
      if (kind === "verify") {
        toast(data.message, data.verified ? "ok" : "error")
        reload()
      } else {
        setReport({ kind, data })
      }
    } catch (problem) {
      toast(problem.message, "error")
    }
    setBusy("")
  }

  async function remove() {
    const sure = await confirm({ title: "Remove " + item.domain + "?", text: "Only the proof record in Forkwise is removed. Your DNS stays as it is.", confirmLabel: "Remove", danger: true })
    if (!sure) return
    await api.del("/api/domains/" + item.id)
    reload()
  }

  return (
    <div className="fw-domain-item">
      <div className="fw-list-row">
        <span className="fw-avatar-s"><Globe size={14} /></span>
        <div className="fw-meta"><strong>{item.domain}</strong><span className={item.verified ? "fw-dns-ok" : "fw-dns-wait"}>{item.verified ? "Verified: you control this domain" : "Not verified yet"}</span></div>
        <button className="fw-btn fw-btn-ghost fw-btn-sm" onClick={() => setOpen(!open)}>{open ? "Hide" : "Manage"}</button>
        <button className="fw-iconbtn fw-iconbtn-sm" aria-label="Remove" onClick={remove}><Trash2 size={14} /></button>
      </div>
      {open && (
        <div className="fw-domain-body">
          {!item.verified && (
            <div className="fw-domain-box">
              <h4>Prove it is yours</h4>
              <p className="fw-muted fw-small">Add this TXT record at your DNS provider, wait a few minutes, then press Verify. Only the domain's owner can do this.</p>
              <div className="fw-list-row"><div className="fw-meta fw-dns-record"><strong><span className="fw-dns-type">TXT</span>{item.record.name}</strong><code>{item.record.value}</code></div><button className="fw-iconbtn fw-iconbtn-sm" aria-label="Copy value" onClick={() => copy(item.record.value, toast)}><Copy size={14} /></button></div>
              <button className="fw-btn fw-btn-primary" disabled={busy === "verify"} onClick={() => call("verify", "/api/domains/verify")}>Verify</button>
            </div>
          )}
          <div className="fw-hrow fw-wrap">
            <button className="fw-btn fw-btn-ghost" disabled={busy === "inspect"} onClick={() => call("inspect", "/api/domains/inspect")}>Check DNS health</button>
            {item.verified && <button className="fw-btn fw-btn-ghost" disabled={busy === "live"} onClick={() => call("live", "/api/domains/live")}>Check the live site</button>}
          </div>
          {report && (
            <div className="fw-domain-box">
              <h4>{report.kind === "live" ? "Live site" : "DNS health"}: score {report.data.score} / 100</h4>
              {report.kind === "live" && <p className="fw-muted fw-small">Ends on {report.data.final_url}, answered {report.data.status} in {report.data.ms} ms{report.data.certificate && report.data.certificate.ok ? ", certificate valid for " + report.data.certificate.days_left + " days" : ""}.</p>}
              {report.kind === "inspect" && report.data.provider && <p className="fw-muted fw-small">Name servers: {report.data.provider}</p>}
              <Issues items={report.data.issues} />
            </div>
          )}
          <Plan domain={item.domain} />
        </div>
      )}
    </div>
  )
}

export default function Domains() {
  const { toast } = useStore()
  const [items, setItems] = useState(null)
  const [domain, setDomain] = useState("")
  const [busy, setBusy] = useState(false)

  function load() {
    api.get("/api/domains").then((data) => setItems(data.domains)).catch((problem) => toast(problem.message, "error"))
  }
  useEffect(() => { load() }, [])

  async function add(event) {
    event.preventDefault()
    setBusy(true)
    try {
      await api.post("/api/domains", { domain: domain.trim() })
      setDomain("")
      load()
    } catch (problem) {
      toast(problem.message, "error")
    }
    setBusy(false)
  }

  return (
    <div className="fw-settings-card">
      <h3>Domains</h3>
      <p className="fw-muted fw-small">Add a domain, prove it is yours with one DNS record, then let Forkwise plan the records for your site and sub domains, check your DNS and email setup, and test the live site. The agent can do the same from a chat ("put my shop on shop.example.com").</p>
      <form onSubmit={add} className="fw-hrow fw-wrap" style={{ margin: "12px 0" }}>
        <input className="fw-input" style={{ flex: 1, minWidth: 220 }} placeholder="example.com" value={domain} onChange={(event) => setDomain(event.target.value)} />
        <button className="fw-btn fw-btn-primary" disabled={busy || !domain.trim()}><Plus size={14} />Add domain</button>
      </form>
      <div className="fw-list">
        {!items && <div className="fw-list-empty">Loading…</div>}
        {items && items.length === 0 && <div className="fw-list-empty">No domains yet.</div>}
        {items && items.map((item) => <Row key={item.id} item={item} reload={load} />)}
      </div>
    </div>
  )
}
