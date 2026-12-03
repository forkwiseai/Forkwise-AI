import { Suspense, useEffect, useState } from "react"
import Tour from "../../components/app/Tour"
import { Navigate, Outlet, useLocation, useNavigate } from "react-router-dom"
import { Menu, PanelLeftOpen } from "lucide-react"
import { autoLink } from "../../lib/ownBrowser"
import { useStore } from "../../lib/store"
import { desktopApp, ensureLinked } from "../../lib/desktop"
import { LogoMark } from "../../components/ui/Logo"
import Sidebar from "../../dash/Sidebar"
import Search from "../../dash/Search"
import Toasts from "../../dash/Toasts"
import ConnectionBanner from "../../dash/ConnectionBanner"
import { ConfirmProvider, IconButton, Skeleton } from "../../dash/kit"
import "../../dash/dash.css"
import "../../dash/layout.css"
import "../../dash/pages.css"
import "../../dash/chat.css"
import ShareDialog from "../../dash/ShareDialog"

const SB_MIN = 200
const SB_MAX = 440
const SB_DEFAULT = 260

function readSidebarWidth() {
  try {
    const value = Number(localStorage.getItem("fw-sb-w"))
    return value >= SB_MIN && value <= SB_MAX ? value : SB_DEFAULT
  } catch (problem) {
    return SB_DEFAULT
  }
}

// The chat list can be dragged wider or narrower, like the workspace panel on the right. Double-click resets.
function SidebarHandle({ width, setWidth }) {
  function start(event) {
    event.preventDefault()
    const startX = event.clientX
    const startWidth = width
    let latest = width
    function move(e) {
      latest = Math.max(SB_MIN, Math.min(SB_MAX, Math.round(window.innerWidth * 0.34), startWidth + (e.clientX - startX)))
      setWidth(latest)
    }
    function up() {
      document.removeEventListener("pointermove", move)
      document.removeEventListener("pointerup", up)
      document.body.classList.remove("dragging", "dragging-sb")
      try { localStorage.setItem("fw-sb-w", String(latest)) } catch (problem) { /* storage blocked */ }
    }
    document.body.classList.add("dragging", "dragging-sb")
    document.addEventListener("pointermove", move)
    document.addEventListener("pointerup", up)
  }
  function reset() {
    setWidth(SB_DEFAULT)
    try { localStorage.setItem("fw-sb-w", String(SB_DEFAULT)) } catch (problem) { /* storage blocked */ }
  }
  function key(event) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return
    event.preventDefault()
    const next = Math.max(SB_MIN, Math.min(SB_MAX, width + (event.key === "ArrowRight" ? 16 : -16)))
    setWidth(next)
    try { localStorage.setItem("fw-sb-w", String(next)) } catch (problem) { /* storage blocked */ }
  }
  return <div className="fw-sb-handle" role="separator" aria-orientation="vertical" aria-label="Resize the chat list" aria-valuemin={SB_MIN} aria-valuemax={SB_MAX} aria-valuenow={width} tabIndex={0} title="Drag to resize, double-click to reset" onPointerDown={start} onDoubleClick={reset} onKeyDown={key} />
}

function readCollapsed() {
  try {
    return localStorage.getItem("fw-sidebar") === "closed"
  } catch (problem) {
    return false
  }
}

function onboardedHere() {
  try {
    return localStorage.getItem("fw-onboarded") === "1"
  } catch (problem) {
    return false
  }
}

export function ShellLoading() {
  return (
    <div className="fw fw-app">
      <div className="fw-sb fw-sb-ghost"><Skeleton lines={8} /></div>
      <main className="fw-main"><div className="fw-page"><Skeleton lines={5} /></div></main>
    </div>
  )
}

export default function AppShell() {
  const { user, ready, theme, toast, meChecked, loadMe } = useStore()
  const navigate = useNavigate()
  const location = useLocation()
  // Arriving from a public page the session was never asked for; ask now instead of sending a signed-in person to /login.
  const [asked, setAsked] = useState(false)
  const needsCheck = ready && !user && !meChecked && !asked
  useEffect(() => {
    if (!needsCheck) return
    loadMe(true).finally(() => setAsked(true))
  }, [needsCheck, loadMe])
  const [collapsed, setCollapsed] = useState(readCollapsed)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [sbWidth, setSbWidth] = useState(readSidebarWidth)
  const inSettings = location.pathname.indexOf("/app/settings") === 0

  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  useEffect(() => {
    document.documentElement.setAttribute("data-dash", "")
    return () => document.documentElement.removeAttribute("data-dash")
  }, [])

  useEffect(() => {
    try {
      localStorage.setItem("fw-sidebar", collapsed ? "closed" : "open")
    } catch (problem) {
      // storage blocked
    }
  }, [collapsed])

  useEffect(() => setMobileOpen(false), [location.pathname])

  useEffect(() => {
    function key(event) {
      const mod = event.ctrlKey || event.metaKey
      if (mod && event.key.toLowerCase() === "b") {
        event.preventDefault()
        setCollapsed((value) => !value)
      }
      if (mod && event.key === ",") {
        event.preventDefault()
        navigate("/app/settings")
      }
    }
    window.addEventListener("keydown", key)
    return () => window.removeEventListener("keydown", key)
  }, [navigate])

  const userId = user && user.id
  useEffect(() => {
    if (!userId || desktopApp()) return undefined
    const timer = setTimeout(() => {
      autoLink().then((linked) => {
        if (linked) toast("Your browser is connected. Forkwise can open tabs in it when you ask.", "ok")
      })
    }, 1500)
    return () => clearTimeout(timer)
  }, [userId])

  useEffect(() => {
    const app = desktopApp()
    if (!app || !userId) return undefined
    ensureLinked().catch(() => {})
    return app.onOpenFolder(() => navigate("/app?folder=1"))
  }, [userId, navigate])

  if (!ready || needsCheck) return <ShellLoading />
  if (!user) return <Navigate to={"/login?next=" + encodeURIComponent(location.pathname + location.search)} replace />
  if (!(user.settings && user.settings.onboarded) && !onboardedHere()) return <Navigate to={"/welcome?next=" + encodeURIComponent(location.pathname + location.search)} replace />

  return (
    <ConfirmProvider>
      <div className={"fw fw-app" + (collapsed ? " is-collapsed" : "") + (inSettings ? " is-settings" : "")} style={{ "--sb-w": sbWidth + "px" }}>
        {!inSettings && <Sidebar onCollapse={() => setCollapsed(true)} mobileOpen={mobileOpen} onMobileClose={() => setMobileOpen(false)} />}
        {!inSettings && !collapsed && <SidebarHandle width={sbWidth} setWidth={setSbWidth} />}
        <main className="fw-main">
          {!inSettings && (
            <div className="fw-mobilebar">
              <IconButton icon={Menu} label="Open menu" onClick={() => setMobileOpen(true)} />
              <LogoMark size={22} />
            </div>
          )}
          {collapsed && !inSettings && (
            <IconButton icon={PanelLeftOpen} label="Show sidebar (Ctrl B)" className="fw-sb-open" onClick={() => setCollapsed(false)} />
          )}
          <Suspense fallback={<div className="fw-page"><Skeleton lines={6} /></div>}>
            <Outlet key={(location.state && location.state.fresh) || "stable"} />
          </Suspense>
        </main>
      </div>
      <Search />
      <ShareDialog />
      <Toasts />
      <ConnectionBanner />
      <Tour />
    </ConfirmProvider>
  )
}
