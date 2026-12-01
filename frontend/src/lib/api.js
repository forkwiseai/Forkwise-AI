import { reportUnreachable } from "./connection"

export const API = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "")

export function apiUrl(path) {
  return API + path
}

async function request(method, url, body) {
  const options = { method, headers: { "x-forkwise": "1" }, credentials: "include" }
  if (body !== undefined && !(body instanceof FormData)) {
    options.headers["Content-Type"] = "application/json"
    options.body = JSON.stringify(body)
  } else if (body instanceof FormData) {
    options.body = body
  }
  let response = null
  try {
    response = await fetch(API + url, options)
  } catch (problem) {
    reportUnreachable()
    const error = new Error("Cannot reach the Forkwise server. Check your connection and try again.")
    error.status = 0
    throw error
  }
  let data = null
  const text = await response.text()
  try {
    data = text ? JSON.parse(text) : {}
  } catch (problem) {
    data = { detail: text }
  }
  if (!response.ok) {
    const error = new Error(readable(data && data.detail) || "Something went wrong (" + response.status + ").")
    error.status = response.status
    error.raw = data && data.detail
    throw error
  }
  return data
}

function readable(detail) {
  if (!detail) return ""
  if (typeof detail === "string") return detail
  if (Array.isArray(detail) && detail.length > 0) return detail[0].msg || "Check the form."
  return String(detail)
}

export const api = {
  get: (url) => request("GET", url),
  post: (url, body) => request("POST", url, body === undefined ? {} : body),
  put: (url, body) => request("PUT", url, body),
  patch: (url, body) => request("PATCH", url, body),
  del: (url) => request("DELETE", url),
}

export function openEvents(runId, after, onEvent, onClose) {
  const source = new EventSource(API + "/api/runs/" + runId + "/events?after=" + after, { withCredentials: true })
  let closed = false
  let lastSeen = Date.now()
  // The server sends a ping every 15 seconds. A silent connection (a proxy or a sleeping laptop
  // can freeze it without an error) is closed and reopened, so the chat never needs a refresh.
  const opened = Date.now()
  const watchdog = setInterval(() => {
    if (closed) return
    // Never connected: the browser may be out of connections to this site (too many tabs), so give
    // up on this attempt and let the chat reload and try again instead of waiting forever.
    const stuck = source.readyState === 0 && Date.now() - opened > 15000
    if (!stuck && Date.now() - lastSeen < 40000) return
    closed = true
    clearInterval(watchdog)
    source.close()
    onClose && onClose(false)
  }, 5000)
  source.addEventListener("ping", () => {
    lastSeen = Date.now()
  })
  source.onmessage = (message) => {
    lastSeen = Date.now()
    let event = null
    try {
      event = JSON.parse(message.data)
    } catch (problem) {
      return
    }
    onEvent(event)
    if (event.type === "done") {
      closed = true
      clearInterval(watchdog)
      source.close()
      onClose && onClose(true)
    }
  }
  source.onerror = () => {
    if (closed) return
    closed = true
    clearInterval(watchdog)
    source.close()
    onClose && onClose(false)
  }
  return () => {
    closed = true
    clearInterval(watchdog)
    source.close()
  }
}

export function rawUrl(wid, path, download) {
  // A shared chat has no workspace of its own for the reader: its files come through the share link.
  if (String(wid || "").startsWith("share:")) return API + "/api/share/" + String(wid).slice(6) + "/raw?path=" + encodeURIComponent(path)
  return API + "/api/ws/" + wid + "/raw?path=" + encodeURIComponent(path) + (download ? "&download=1" : "")
}

export async function upload(wid, files) {
  const form = new FormData()
  for (const file of files) form.append("files", file)
  return request("POST", "/api/ws/" + wid + "/upload", form)
}

export function socketUrl(path) {
  if (API) return API.replace(/^http/, "ws") + path
  const scheme = window.location.protocol === "https:" ? "wss://" : "ws://"
  return scheme + window.location.host + path
}
