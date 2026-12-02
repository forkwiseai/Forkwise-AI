import { useEffect, useState } from "react"
import { api } from "./api"
import { POSTS } from "../content/posts"

// Blog posts come from the server (written in the app's editor). Posts that shipped inside the website are still
// shown until an admin imports them; a server post with the same slug replaces the built-in one.

const DATE = new Intl.DateTimeFormat("en-US", { month: "long", day: "numeric", year: "numeric" })
const DATE_FA = new Intl.DateTimeFormat("fa-IR-u-ca-persian", { month: "long", day: "numeric", year: "numeric" })

export function postDate(post) {
  if (post.date) return post.date
  if (!post.published_at) return "Draft"
  return (post.lang === "fa" ? DATE_FA : DATE).format(new Date(post.published_at * 1000))
}

export function fromServer(post) {
  return { ...post, source: "server", date: postDate(post), design: post.design || {} }
}

const BUILT_IN = POSTS.map((post) => ({ ...post, source: "site", design: {}, lang: "en", cover: post.cover || "" }))

function merge(server) {
  const slugs = new Set(server.map((post) => post.slug))
  const shown = server.map(fromServer).concat(BUILT_IN.filter((post) => !slugs.has(post.slug)))
  return shown.sort((a, b) => (b.published_at || Date.parse(b.date) / 1000 || 0) - (a.published_at || Date.parse(a.date) / 1000 || 0))
}

export function useBlogPosts() {
  const [posts, setPosts] = useState(() => merge([]))
  useEffect(() => {
    let live = true
    api.get("/api/blog").then((data) => { if (live) setPosts(merge(data.posts || [])) }).catch(() => {})
    return () => { live = false }
  }, [])
  return posts
}

export function useBlogPost(slug) {
  const builtIn = BUILT_IN.find((post) => post.slug === slug) || null
  const [state, setState] = useState({ post: builtIn, loading: true })
  useEffect(() => {
    let live = true
    setState({ post: builtIn, loading: true })
    api.get("/api/blog/posts/" + encodeURIComponent(slug))
      .then((data) => { if (live) setState({ post: fromServer(data.post), loading: false }) })
      .catch(() => { if (live) setState({ post: builtIn, loading: false }) })
    return () => { live = false }
  }, [slug])
  return state
}

export const BUILT_IN_POSTS = POSTS

// The article's look, as CSS custom properties and class names.
export function designStyle(post) {
  const design = post.design || {}
  const style = {}
  if (design.accent) style["--post-accent"] = design.accent
  style["--cover-focus"] = (design.focus === undefined ? 50 : design.focus) + "%"
  return style
}

export function designClass(post) {
  const design = post.design || {}
  return ["layout-" + (design.layout || "classic"), "font-" + (design.font || "sans"), design.dark_cover ? "dark-cover" : "", post.lang === "fa" || post.lang === "ar" ? "is-rtl" : ""].filter(Boolean).join(" ")
}

let fontLoaded = false
export function useRtlFont(post) {
  const rtl = post && (post.lang === "fa" || post.lang === "ar")
  useEffect(() => {
    if (!rtl || fontLoaded) return
    fontLoaded = true
    const link = document.createElement("link")
    link.rel = "stylesheet"
    link.href = "https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;500;700;800&display=swap"
    document.head.appendChild(link)
  }, [rtl])
}

const FA_DIGITS = new Intl.NumberFormat("fa-IR")

export function readTime(post) {
  if (post.lang === "fa") return FA_DIGITS.format(post.minutes || 1) + " دقیقه مطالعه"
  if (post.lang === "ar") return new Intl.NumberFormat("ar").format(post.minutes || 1) + " دقائق للقراءة"
  return (post.minutes || 1) + " min read"
}

export function allPostsLabel(post) {
  return post.lang === "fa" ? "همهٔ مطالب" : post.lang === "ar" ? "كل المقالات" : "All posts"
}
