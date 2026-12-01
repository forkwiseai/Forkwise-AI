import { useEffect, useState } from "react"

// Knows whether Forkwise can reach its server. When the network drops (Wi-Fi off, laptop asleep, the
// server restarting), it notices, retries on its own with growing pauses, lets the user retry at once,
// and tells every open chat to pick its live run back up when the connection returns.

const API = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "")
const PAUSES = [1500, 3000, 5000, 8000, 13000, 20000, 30000]

const listeners = new Set()
let state = { online: true, checking: false, attempt: 0, nextAt: 0, since: 0 }
let timer = null

function publish(next) {
  state = { ...state, ...next }
  for (const listener of listeners) listener(state)
}

async function probe() {
  try {
    const response = await fetch(API + "/api/health", { credentials: "include", cache: "no-store" })
    return response.ok || response.status < 500
  } catch (problem) {
    return false
  }
}

function schedule() {
  clearTimeout(timer)
  const pause = PAUSES[Math.min(state.attempt, PAUSES.length - 1)]
  publish({ nextAt: Date.now() + pause })
  timer = setTimeout(() => reconnect(), pause)
}

export async function reconnect() {
  if (state.checking) return state.online
  clearTimeout(timer)
  publish({ checking: true })
  const ok = typeof navigator !== "undefined" && navigator.onLine === false ? false : await probe()
  if (ok) {
    const wasOffline = !state.online
    publish({ online: true, checking: false, attempt: 0, nextAt: 0, since: 0 })
    if (wasOffline) window.dispatchEvent(new CustomEvent("fw-reconnected"))
    return true
  }
  publish({ online: false, checking: false, attempt: state.attempt + 1, since: state.since || Date.now() })
  schedule()
  return false
}

// Called by the API client when a request could not reach the server at all.
export function reportUnreachable() {
  if (!state.online) return
  publish({ online: false, attempt: 0, since: Date.now() })
  reconnect()
}

if (typeof window !== "undefined") {
  window.addEventListener("offline", () => {
    if (state.online) publish({ online: false, attempt: 0, since: Date.now() })
    schedule()
  })
  window.addEventListener("online", () => {
    publish({ attempt: 0 })
    reconnect()
  })
}

export function connectionState() {
  return state
}

export function useConnection() {
  const [value, setValue] = useState(state)
  useEffect(() => {
    listeners.add(setValue)
    setValue(state)
    return () => listeners.delete(setValue)
  }, [])
  return value
}
