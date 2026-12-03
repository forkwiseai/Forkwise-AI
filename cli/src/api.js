// The Forkwise REST API with the terminal's key, and the live event stream of a run.

class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

function client(server, key) {
  const base = String(server).replace(/\/+$/, "")

  async function request(method, path, body) {
    const headers = { "x-forkwise": "1", Accept: "application/json", "User-Agent": "forkwise-cli" }
    if (key) headers.Authorization = "Bearer " + key
    if (body !== undefined) headers["Content-Type"] = "application/json"
    let response
    try {
      response = await fetch(base + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
    } catch (problem) {
      throw new ApiError("Cannot reach " + base + ". Check your internet connection.", 0)
    }
    const text = await response.text()
    let data = {}
    try {
      data = text ? JSON.parse(text) : {}
    } catch (problem) {
      data = { detail: text.slice(0, 200) }
    }
    if (!response.ok) {
      let detail = data.detail
      if (Array.isArray(detail)) detail = detail[0] && detail[0].msg
      throw new ApiError(String(detail || "Request failed (" + response.status + ")"), response.status)
    }
    return data
  }

  // Server-sent events: calls onEvent for each event until the run ends, the signal aborts, or the stream drops.
  async function events(runId, after, onEvent, signal) {
    const headers = { Accept: "text/event-stream", "User-Agent": "forkwise-cli" }
    if (key) headers.Authorization = "Bearer " + key
    const response = await fetch(base + "/api/runs/" + runId + "/events?after=" + after, { headers, signal })
    if (!response.ok) throw new ApiError("The run stream answered " + response.status, response.status)
    const decoder = new TextDecoder()
    let buffer = ""
    for await (const chunk of response.body) {
      buffer += decoder.decode(chunk, { stream: true })
      let cut
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, cut)
        buffer = buffer.slice(cut + 2)
        if (block.startsWith("event: ping")) continue
        const data = block.split("\n").filter((line) => line.startsWith("data: ")).map((line) => line.slice(6)).join("\n")
        if (!data) continue
        try {
          onEvent(JSON.parse(data))
        } catch (problem) {
          // a malformed event is skipped, the stream goes on
        }
      }
    }
  }

  return {
    base,
    get: (path) => request("GET", path),
    post: (path, body) => request("POST", path, body === undefined ? {} : body),
    patch: (path, body) => request("PATCH", path, body),
    events,
  }
}

module.exports = { client, ApiError }
