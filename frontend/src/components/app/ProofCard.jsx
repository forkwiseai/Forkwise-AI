import { useState } from "react"
import { CheckCircle2, CircleAlert, ChevronDown, ExternalLink, ShieldCheck, ShieldAlert } from "lucide-react"
import { rawUrl } from "../../lib/api"

// The evidence under a finished task: which checks really ran, where to see the result, what changed and what it
// cost. Built by the server from what happened in the run, not from what the model says about itself.
function duration(seconds) {
  if (!seconds) return ""
  if (seconds < 60) return seconds + "s"
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return minutes + " min"
  return Math.floor(minutes / 60) + " h " + (minutes % 60) + " min"
}

export default function ProofCard({ proof, wid }) {
  const [open, setOpen] = useState(false)
  if (!proof) return null
  const checked = proof.status === "checked"
  const failed = (proof.checks || []).filter((item) => !item.ok).length
  const title = checked ? "Checked before it was handed over" : proof.status === "stopped" ? "Stopped before it was finished" : "Finished, not fully checked"
  const facts = [
    proof.files ? proof.files + (proof.files === 1 ? " file changed" : " files changed") : "",
    duration(proof.seconds),
    proof.cost ? "$" + proof.cost.toFixed(proof.cost < 0.1 ? 3 : 2) : "",
  ].filter(Boolean)
  return (
    <div className={"fw-proof" + (checked ? " is-ok" : " is-warn")}>
      <button type="button" className="fw-proof-head" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span className="fw-proof-icon">{checked ? <ShieldCheck size={16} /> : <ShieldAlert size={16} />}</span>
        <span className="fw-proof-title">{title}</span>
        <span className="fw-proof-facts">{facts.join(" · ")}{failed ? " · " + failed + " to look at" : ""}</span>
        <ChevronDown size={14} className={"fw-proof-chev" + (open ? " is-open" : "")} />
      </button>
      {open && (
        <div className="fw-proof-body">
          <ul className="fw-proof-list">
            {(proof.checks || []).map((item, index) => (
              <li key={index} className={item.ok ? "is-ok" : "is-bad"}>
                {item.ok ? <CheckCircle2 size={14} /> : <CircleAlert size={14} />}
                <span>{item.text}</span>
              </li>
            ))}
            {(proof.checks || []).length === 0 && <li className="is-bad"><CircleAlert size={14} /><span>No automatic check ran for this task.</span></li>}
          </ul>
          {(proof.preview || proof.shot) && (
            <div className="fw-proof-links">
              {proof.preview && <a href={proof.preview} target="_blank" rel="noreferrer noopener"><ExternalLink size={13} /> Open the live preview</a>}
              {proof.shot && wid && <a href={rawUrl(wid, proof.shot)} target="_blank" rel="noreferrer noopener"><ExternalLink size={13} /> Last screenshot</a>}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
