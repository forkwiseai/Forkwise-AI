import { useEffect, useState } from "react"
import { createPortal } from "react-dom"
import { RefreshCw, WifiOff } from "lucide-react"
import { reconnect, useConnection } from "../lib/connection"

// Shown while Forkwise cannot reach its server. It retries by itself (the countdown is visible), the button
// retries at once, and when the connection is back every open chat picks its live run up where it stopped.
export default function ConnectionBanner() {
  const state = useConnection()
  const [, setTick] = useState(0)
  const [back, setBack] = useState(false)
  useEffect(() => {
    if (state.online) return undefined
    const timer = setInterval(() => setTick((value) => value + 1), 1000)
    return () => clearInterval(timer)
  }, [state.online])
  useEffect(() => {
    function shown() {
      setBack(true)
      setTimeout(() => setBack(false), 2600)
    }
    window.addEventListener("fw-reconnected", shown)
    return () => window.removeEventListener("fw-reconnected", shown)
  }, [])
  if (state.online && !back) return null
  if (state.online) return createPortal(<div className="fw fw-portal"><div className="fw-net is-back" role="status">Connected again. Your chats are up to date.</div></div>, document.body)
  const wait = Math.max(0, Math.ceil((state.nextAt - Date.now()) / 1000))
  const deviceOffline = typeof navigator !== "undefined" && navigator.onLine === false
  return createPortal(
    <div className="fw fw-portal"><div className="fw-net" role="alert">
      <WifiOff size={15} />
      <span className="fw-net-text">{deviceOffline ? "You are offline." : "Can't reach Forkwise."} {state.checking ? "Reconnecting…" : wait > 0 ? "Retrying in " + wait + "s." : ""} The agent keeps working on the server.</span>
      <button type="button" className="fw-net-btn" onClick={() => reconnect()} disabled={state.checking}><RefreshCw size={13} className={state.checking ? "fw-spin" : ""} />Reconnect</button>
    </div></div>,
    document.body
  )
}
