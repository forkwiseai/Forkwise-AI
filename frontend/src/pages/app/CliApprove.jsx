import { useEffect, useState } from "react"
import { Navigate, useSearchParams } from "react-router-dom"
import { Check, Laptop, ShieldCheck, Terminal, X } from "lucide-react"
import { api } from "../../lib/api"
import { useStore } from "../../lib/store"
import { LogoMark } from "../../components/ui/Logo"

// forkwise login in a terminal opens this page: the person checks the code and lets the terminal in.
export function CliApprove() {
  const { user, ready } = useStore()
  const [params] = useSearchParams()
  const code = (params.get("code") || "").toUpperCase()
  const [info, setInfo] = useState(null)
  const [state, setState] = useState("loading")
  const [error, setError] = useState("")

  useEffect(() => {
    if (!user || !code) return
    api.get("/api/cli/code/" + encodeURIComponent(code)).then((data) => { setInfo(data); setState(data.approved ? "done" : "ask") })
      .catch((problem) => { setError(problem.message); setState("error") })
  }, [user, code])

  if (!ready) return <div className="fw fw-auth-loading" />
  if (!user) return <Navigate to={"/login?next=" + encodeURIComponent("/cli?code=" + code)} replace />

  async function answer(yes) {
    setState("busy")
    try {
      await api.post(yes ? "/api/cli/approve" : "/api/cli/deny", { code })
      setState(yes ? "done" : "denied")
    } catch (problem) {
      setError(problem.message)
      setState("error")
    }
  }

  return (
    <div className="fw fw-cli-page">
      <div className="fw-cli-card">
        <div className="fw-cli-logos"><LogoMark size={34} /><span className="fw-cli-dots"><i /><i /><i /></span><span className="fw-cli-term"><Terminal size={20} /></span></div>
        {state === "loading" && <p className="fw-cli-text">Checking the code…</p>}
        {state === "error" && (<><h1>That did not work</h1><p className="fw-cli-text">{error}</p></>)}
        {(state === "ask" || state === "busy") && info && (
          <>
            <h1>Connect the Forkwise terminal?</h1>
            <p className="fw-cli-text">A terminal on <b><Laptop size={14} /> {info.host}</b>{info.platform ? " (" + info.platform + ")" : ""} wants to use your account as <b>{user.email}</b>.</p>
            <div className="fw-cli-code" aria-label="Code">{code.split("").map((ch, index) => <span key={index} className={ch === "-" ? "dash" : ""}>{ch}</span>)}</div>
            <p className="fw-cli-hint"><ShieldCheck size={14} /> Only continue if this matches the code in your terminal. The terminal can then chat with Forkwise and let it work in the folder you ran it in.</p>
            <div className="fw-cli-actions">
              <button type="button" className="fw-cli-no" onClick={() => answer(false)} disabled={state === "busy"}><X size={15} />Cancel</button>
              <button type="button" className="fw-cli-yes" onClick={() => answer(true)} disabled={state === "busy"} autoFocus><Check size={15} />Approve</button>
            </div>
          </>
        )}
        {state === "done" && (<><h1>You're in</h1><p className="fw-cli-text">Go back to your terminal. It is signed in and ready. You can close this tab.</p></>)}
        {state === "denied" && (<><h1>Cancelled</h1><p className="fw-cli-text">The terminal was not signed in.</p></>)}
      </div>
    </div>
  )
}
