// Vendor-agnostic, privacy-respecting conversion events.
//
// NO tracker is loaded by default. Events are no-ops until a provider is
// configured at build time via Vite env vars, e.g.:
//
//   # Plausible (cloud or self-hosted)
//   VITE_ANALYTICS_PROVIDER=plausible
//   VITE_ANALYTICS_DOMAIN=forkwiseai.com
//   VITE_ANALYTICS_SRC=https://plausible.io/js/script.js   # optional override
//
//   # Umami (cloud or self-hosted)
//   VITE_ANALYTICS_PROVIDER=umami
//   VITE_ANALYTICS_WEBSITE_ID=<website id from Umami>
//   VITE_ANALYTICS_SRC=https://cloud.umami.is/script.js    # optional override
//
// Both providers are cookieless and collect no personal data. On top of that
// this layer: respects Do Not Track, only sends the allowlisted event names
// below, and only forwards primitive (string/number/boolean) properties.
// Never pass prompt text, emails, names, or project content as properties.
// Before enabling a provider in production, mention it in the privacy policy.

const EVENTS = new Set([
  "hero_prompt_submit",
  "demo_click",
  "github_star_click",
  "signup_complete",
  "first_project_created",
  "pricing_view",
])

const provider = (import.meta.env.VITE_ANALYTICS_PROVIDER || "").toLowerCase()
const domain = import.meta.env.VITE_ANALYTICS_DOMAIN || ""
const websiteId = import.meta.env.VITE_ANALYTICS_WEBSITE_ID || ""
const scriptSrc =
  import.meta.env.VITE_ANALYTICS_SRC ||
  (provider === "plausible"
    ? "https://plausible.io/js/script.js"
    : provider === "umami"
      ? "https://cloud.umami.is/script.js"
      : "")

let loadStarted = false
const queue = []

function enabled() {
  if (typeof window === "undefined" || typeof document === "undefined") return false
  if (navigator.doNotTrack === "1" || window.doNotTrack === "1") return false
  if (provider === "plausible") return Boolean(domain && scriptSrc)
  if (provider === "umami") return Boolean(websiteId && scriptSrc)
  return false
}

function dispatch(name, props) {
  try {
    if (provider === "plausible" && typeof window.plausible === "function") {
      window.plausible(name, props ? { props } : undefined)
      return true
    }
    if (provider === "umami" && window.umami && typeof window.umami.track === "function") {
      window.umami.track(name, props)
      return true
    }
  } catch (problem) {
    return true // analytics must never break the app; drop the event
  }
  return false
}

function load() {
  if (loadStarted) return
  loadStarted = true
  const script = document.createElement("script")
  script.defer = true
  script.src = scriptSrc
  if (provider === "plausible") script.setAttribute("data-domain", domain)
  if (provider === "umami") script.setAttribute("data-website-id", websiteId)
  script.onload = () => {
    while (queue.length) {
      const [name, props] = queue.shift()
      dispatch(name, props)
    }
  }
  script.onerror = () => queue.length = 0
  document.head.appendChild(script)
}

function cleanProps(props) {
  if (!props || typeof props !== "object") return undefined
  const clean = {}
  for (const [key, value] of Object.entries(props)) {
    if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
      clean[key] = typeof value === "string" ? value.slice(0, 80) : value
    }
  }
  return Object.keys(clean).length ? clean : undefined
}

export function track(name, props) {
  if (!EVENTS.has(name) || !enabled()) return
  const clean = cleanProps(props)
  if (!dispatch(name, clean)) {
    if (queue.length < 20) queue.push([name, clean])
    load()
  }
}

// Call once when the signed-in user's first project/chat is created.
// TODO(wiring): the creation point lives in the app shell (dash/), which was
// not located when this layer was added; call this from the success handler
// of the first chat/project creation request. The localStorage flag keeps it
// to once per browser; it stores no personal data.
export function trackFirstProjectCreated() {
  try {
    if (localStorage.getItem("fw-first-project-tracked")) return
    localStorage.setItem("fw-first-project-tracked", "1")
  } catch (problem) {
    // storage unavailable: still emit, duplicates are better than silence
  }
  track("first_project_created")
}
