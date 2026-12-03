import { lazy, Suspense, useEffect, useLayoutEffect } from "react"
import { createRoot } from "react-dom/client"
import { BrowserRouter, Navigate, Route, Routes, useLocation, useParams } from "react-router-dom"
import "./styles/base.css"
import "./styles/site.css"
import "./styles/app.css"
import "./styles/polish.css"
import "./styles/flat.css"
import "./styles/upgrade.css"
import "./styles/fixes.css"
import { StoreProvider, useStore } from "./lib/store"
import { ConfirmProvider } from "./components/ui/Modal"
import { PageSkeleton } from "./components/ui/Skeleton"
import 'katex/dist/katex.min.css';

function named(loader, name) {
  return lazy(() => loader().then((module) => ({ default: module[name] })))
}

const Login = named(() => import("./pages/auth/Auth"), "Login")
const Register = named(() => import("./pages/auth/Auth"), "Register")
const Verify = named(() => import("./pages/auth/Auth"), "Verify")
const Forgot = named(() => import("./pages/auth/Auth"), "Forgot")
const Reset = named(() => import("./pages/auth/Auth"), "Reset")
const Welcome = named(() => import("./pages/auth/Auth"), "Welcome")
const loadAppShell = () => import("./pages/app/AppShell")
const loadAppHome = () => import("./pages/app/Home")
const loadChat = () => import("./pages/app/Chat")
const AppShell = lazy(loadAppShell)
const AppHome = lazy(loadAppHome)
const Chat = lazy(loadChat)

// Start downloading the app before it is opened, so the click does not wait for it.
let appPrefetched = false
function prefetchApp() {
  if (appPrefetched) return
  const link = navigator.connection || {}
  if (link.saveData || /(^|-)2g$/.test(link.effectiveType || "")) return
  appPrefetched = true
  loadAppShell().catch(() => { appPrefetched = false })
  loadAppHome().catch(() => {})
  loadChat().catch(() => {})
}

function watchAppLinks() {
  function near(event) {
    const anchor = event.target && event.target.closest ? event.target.closest("a[href]") : null
    if (!anchor) return
    const href = anchor.getAttribute("href") || ""
    if (href.indexOf("/app") === 0 || href === "/login" || href === "/register") prefetchApp()
  }
  document.addEventListener("pointerover", near, { passive: true })
  document.addEventListener("touchstart", near, { passive: true })
  document.addEventListener("focusin", near)
  const idle = window.requestIdleCallback || ((callback) => setTimeout(callback, 2500))
  window.addEventListener("load", () => idle(prefetchApp, { timeout: 6000 }), { once: true })
  if (document.readyState === "complete") idle(prefetchApp, { timeout: 6000 })
}
if (typeof window !== "undefined") watchAppLinks()

// Shown while the app code downloads. It already wears the app's theme, so there is no black flash.
function AppBoot() {
  const { theme } = useStore()
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme
    document.documentElement.style.background = theme === "dark" ? "#11110f" : "#fcfbf8"
  }, [theme])
  return (
    <div className="fw fw-app">
      <div className="fw-sb fw-sb-ghost" />
      <main className="fw-main"><div className="fw-page" /></main>
    </div>
  )
}
const Settings = lazy(() => import("./pages/app/Settings"))
const Projects = named(() => import("./pages/app/Projects"), "Projects")
const Creations = named(() => import("./pages/app/Creations"), "Creations")
const CliApprove = named(() => import("./pages/app/CliApprove"), "CliApprove")
const BlogAdmin = named(() => import("./pages/app/BlogAdmin"), "BlogAdmin")
const BlogEditorPage = named(() => import("./pages/app/BlogAdmin"), "BlogEditorPage")
const Project = named(() => import("./pages/app/Projects"), "Project")
const Billing = named(() => import("./pages/app/More"), "Billing")
const Customize = lazy(() => import("./pages/app/Customize"))
const Automations = lazy(() => import("./pages/app/Automations"))
const Venture = lazy(() => import("./pages/app/Venture"))
const Admin = named(() => import("./pages/app/Admin"), "Admin")
const AppTemplates = named(() => import("./pages/app/More"), "AppTemplates")
const Design = lazy(() => import("./pages/app/Design"))
const Plugins = lazy(() => import("./pages/app/Plugins"))
const Share = lazy(() => import("./pages/app/Share"))

// Studio was folded into the agent: old links open the same chat
function StudioRedirect() {
  const { chatId } = useParams()
  return <Navigate to={"/app/c/" + chatId} replace />
}

function Toasts() {
  const { toasts } = useStore()
  const location = useLocation()
  if (location.pathname.indexOf("/app") === 0) return null
  return (
    <div className="toasts" role="status">
      {toasts.map((item) => <div key={item.id} className={"toast " + item.kind}>{item.text}</div>)}
    </div>
  )
}

// The marketing site lives in src/mk and is not part of the open-source repository.
// Without it, "/" opens the app and site pages (docs, pricing, legal) open on forkwiseai.com.
const site = Object.values(import.meta.glob("./mk/routes.jsx", { eager: true }))[0]
const SITE_URL = "https://forkwiseai.com"

function ToSite() {
  const location = useLocation()
  useEffect(() => {
    window.location.replace(SITE_URL + location.pathname + location.search + location.hash)
  }, [location])
  return <PageSkeleton />
}

function openSourceRoutes() {
  return [
    <Route key="home" path="/" element={<Navigate to="/app" replace />} />,
    ...["docs", "docs/*", "pricing", "download", "developers", "open-source", "changelog", "blog", "blog/*", "privacy", "terms", "security", "contact", "about", "product", "use-cases"].map((path) => (
      <Route key={path} path={"/" + path} element={<ToSite />} />
    )),
    <Route key="any" path="*" element={<Navigate to="/app" replace />} />,
  ]
}

function Bare({ children }) {
  return <Suspense fallback={<div className="auth-loading" />}>{children}</Suspense>
}


function App() {
  return (
    <BrowserRouter>
      <Routes>
        {site ? site.siteRoutes() : openSourceRoutes()}
        <Route path="/login" element={<Bare><Login /></Bare>} />
        <Route path="/register" element={<Bare><Register /></Bare>} />
        <Route path="/verify" element={<Bare><Verify /></Bare>} />
        <Route path="/forgot" element={<Bare><Forgot /></Bare>} />
        <Route path="/reset/:token" element={<Bare><Reset /></Bare>} />
        <Route path="/welcome" element={<Bare><Welcome /></Bare>} />
        <Route path="/share/:token" element={<Bare><Share /></Bare>} />
        <Route path="/cli" element={<Bare><CliApprove /></Bare>} />
        <Route path="/studio" element={<Navigate to="/app" replace />} />
        <Route path="/studio/:chatId" element={<StudioRedirect />} />
        <Route path="/app" element={<Suspense fallback={<AppBoot />}><AppShell /></Suspense>}>
          <Route index element={<AppHome kind="chat" />} />
          <Route path="code" element={<AppHome kind="code" />} />
          <Route path="design" element={<Design />} />
          <Route path="plugins" element={<Plugins />} />
          <Route path="studio" element={<Navigate to="/app" replace />} />
          <Route path="studio/:chatId" element={<StudioRedirect />} />
          <Route path="automations" element={<Automations />} />
          <Route path="venture" element={<Venture />} />
          <Route path="venture/:ventureId" element={<Venture />} />
          <Route path="customize" element={<Customize />} />
          <Route path="customize/:tab" element={<Customize />} />
          <Route path="c/:chatId" element={<Chat />} />
          <Route path="templates" element={<AppTemplates />} />
          <Route path="projects" element={<Projects />} />
          <Route path="creations" element={<Creations />} />
          <Route path="blog" element={<BlogAdmin />} />
          <Route path="blog/:postId" element={<BlogEditorPage />} />
          <Route path="projects/:projectId" element={<Project />} />
          <Route path="settings" element={<Settings />} />
          <Route path="settings/:tab" element={<Settings />} />
          <Route path="billing" element={<Billing />} />
          <Route path="admin" element={<Admin />} />
        </Route>
      </Routes>
      <Toasts />
    </BrowserRouter>
  )
}

createRoot(document.getElementById("root")).render(
  <StoreProvider>
  <ConfirmProvider>
    <App />
  </ConfirmProvider>
  </StoreProvider>
)
