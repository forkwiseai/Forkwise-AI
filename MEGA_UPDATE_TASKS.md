# Forkwise — Biggest Update: Task List and Status

## Status (updated 2026-12-02)

**Done (PR #84):**
- N1 Tailwind entry guard: catches a missing `@import "tailwindcss"` and Tailwind 3 directives, on every edit and before finishing. This was the real cause of the unstyled shop.
- N2 Site check flags an unstyled page: utility classes whose computed style shows no effect.
- N3 Vision fallback: a vision model describes screenshots for text-only models. The shop run's model was blind.
- N4 Compaction: broken summaries are rejected; every user message and the on-disk file list are appended. The agent had forgotten its files.
- N5 Reply-language guard (English, German or Korean drift in a Persian chat); model id stored on every message.
- N6 Missing pictures, empty picture boxes, default grey buttons, full-width product photos.
- N7 Fixed a NameError when a run hits the plan's money limit.
- #1, #2 RTL / language-aware scaffold (fa, ar, he): lang, dir, font, locale helpers (toman, Jalali dates).
- #13, #23 RTL checks (Persian page without dir="rtl").
- #18 Auth checks: fake sign-in, password checked in the browser, plain-text passwords.
- #24 Site check acts like a visitor: clicks add-to-cart, wishlist and filters, searches, and reports 4xx and JS errors.
- #28 (partial) Dead controls: href="#", empty onClick.
- #31 API contract: frontend calls vs FastAPI routes (missing route, wrong method, body vs query).
- #164 commercial-website and frontend-design skills: shops must really work, Tailwind 4 rule, customer walk-through.
- N8 Edit-churn detection: after 6 edits of one file the agent is told to look for the root cause, and the advisor is asked.
- #67 First-run tour of the app (desktop and phone), replayable from the account menu.
- #206 Creations: a gallery of every site, document, image and video across chats, with a viewer and downloads.

**Dropped (no value, or harmful):**
- #126 Touch Bar: Apple discontinued it.
- #153 GraphQL endpoint: duplicates REST and adds surface.
- #224 Real-time collaborative editing: months of work for little gain right now.
- #225 Custom fine-tuning: cost with no proven benefit.

**Needs Hooman (credentials or accounts; I prepare everything else):**
- #158, #179, #180, #181: release token write access and SERVER_* secrets.
- #188, #189: App Store and Play Store accounts and submission.
- #199: community server.

---

## Goal: از 70% به 97% کیفیت — قوی‌ترین رقیب همه agent ها

---

## A. AGENT CORE — کیفیت تولید کد (42 tasks)

### A1. Scaffold & Code Generation (12)
1. **RTL scaffold variant** — `scaffolds.py` always generates `<html lang="en">`. Add RTL variant: `lang="fa"`, `dir="rtl"`, Vazirmatn font, Persian digits, Jalali dates.
2. **Scaffold per-language detection** — Detect user's language from prompt and auto-select scaffold variant (EN/FA/AR/etc.).
3. **Scaffold CSS logical properties** — Replace all physical CSS (`margin-left`, `text-align: left`, `padding-right`) with logical properties (`margin-inline-start`, `text-align: start`, `padding-inline-end`).
4. **Scaffold Tailwind 4 RTL** — Add `@variant rtl` and RTL-aware utility classes to the Tailwind config scaffold.
5. **Scaffold dark mode** — Generated projects should include dark mode toggle with `prefers-color-scheme` and manual override by default.
6. **Scaffold SEO defaults** — Include `<meta description>`, Open Graph tags, `robots.txt`, `sitemap.xml` generation in scaffolds.
7. **Scaffold accessibility baseline** — Add `aria-label`, skip-to-content link, focus management, keyboard navigation in generated layouts.
8. **Scaffold responsive breakpoints** — Default responsive grid system in scaffolds with mobile-first approach (not just desktop-down).
9. **Scaffold error boundary** — Include React error boundary component in every generated project.
10. **Scaffold 404 page** — Auto-generate 404 page and catch-all route in every web project scaffold.
11. **Scaffold loading states** — Include skeleton/loading state components in scaffolds instead of bare spinners.
12. **Scaffold environment config** — Generate `.env.example` with documented variables for every project type.

### A2. Weblint & Code Quality (10)
13. **RTL-specific weblint checks** — Detect physical CSS properties, wrong `lang` attribute, missing `dir`, mixed LTR/RTL text.
14. **Weblint image optimization** — Flag images without `loading="lazy"`, missing `width`/`height`, uncompressed assets.
15. **Weblint form validation** — Check forms have proper validation, `required` attributes, error messages, `novalidate` patterns.
16. **Weblint dependency audit** — Flag known vulnerable packages, unused dependencies, duplicate packages.
17. **Weblint API error handling** — Detect fetch/axios calls without error handling, missing loading states, no retry logic.
18. **Weblint authentication checks** — Flag pages behind auth that don't check auth state, missing token refresh, no logout handler.
19. **Weblint performance rules** — Flag large bundle imports, missing code splitting, unnecessary re-renders, inline styles in loops.
20. **Weblint database safety** — Detect SQL injection vectors, missing parameterized queries, raw string interpolation in queries.
21. **Weblint environment leaks** — Flag hardcoded API keys, secrets in source, `.env` files in git.
22. **Weblint TypeScript strictness** — Encourage and check for `strict: true`, proper type annotations, no `any` escape hatches.

### A3. Sitecheck & Verification (6)
23. **Sitecheck RTL layout verification** — Check text alignment, number display, icon mirroring, navigation direction in RTL pages.
24. **Sitecheck interactive element testing** — Test buttons, forms, dropdowns, modals actually work (click + verify state change).
25. **Sitecheck API endpoint verification** — After building an API, actually call every endpoint and verify responses match schema.
26. **Sitecheck cross-browser baseline** — Check rendering on Chrome, Firefox, Safari viewport equivalents (not just widths).
27. **Sitecheck performance metrics** — Measure and report LCP, FID, CLS; flag if above thresholds.
28. **Sitecheck link verification** — Follow every `<a>` and `<Link>` and verify target exists (internal routes, API endpoints).

### A4. Verifier & Build System (4)
29. **Verifier database migration check** — Verify database schema matches models, run migrations, check seed data.
30. **Verifier end-to-end flow testing** — After building a full app, run user journey: register → login → use feature → verify data persists.
31. **Verifier API contract testing** — Verify frontend API calls match backend route signatures (method, path, body shape).
32. **Verifier mobile responsiveness** — Run mobile viewport checks on every page of generated sites.

### A5. Agent Intelligence (10)
33. **Multi-step planning improvement** — Agent should break complex tasks into phases and present a plan before diving in.
34. **Context window management** — Smart compaction that preserves code snippets and decisions, not just text summary.
35. **Error recovery patterns** — When a build fails, agent should diagnose root cause systematically instead of random fixes.
36. **Agent memory across sessions** — Remember project decisions, architecture choices, coding conventions per project.
37. **Agent skill auto-selection** — Based on task analysis, automatically load relevant skills before starting work.
38. **Agent advisor usage optimization** — Use advisor for architecture decisions, not just when stuck.
39. **Model fallback chain** — If primary model fails/stalls, automatically try next best model instead of blocking.
40. **Agent progress estimation** — Provide time estimates and progress percentage for multi-step tasks.
41. **Agent parallel execution** — Run independent sub-tasks in parallel (e.g., frontend + backend simultaneously).
42. **Agent self-review** — After completing work, run a reviewer agent to catch issues before presenting to user.

---

## B. CONVERSATIONAL AI — قابلیت چت‌بات هوشمند (18 tasks)

### B1. Core Conversational Feature (8)
43. **Conversational AI engine** — Build an AI chat assistant within Forkwise that users can talk to naturally about their projects, code, and general topics.
44. **Context-aware responses** — Chat assistant knows about the current project, files, recent changes, and can answer questions about them.
45. **Code explanation mode** — User selects code and asks "explain this" — AI gives clear, educational explanation.
46. **Debugging assistant** — Paste error → AI analyzes stack trace, suggests fix, and can apply it with one click.
47. **Architecture advisor** — Describe what you want to build → AI suggests tech stack, architecture, folder structure.
48. **Learning mode** — AI teaches programming concepts using the user's own code as examples.
49. **Code review conversation** — AI reviews code like a senior engineer: style, bugs, performance, security.
50. **Multi-language support** — Conversational AI works in Persian, Arabic, English, and other languages with proper RTL rendering.

### B2. Advanced Chat Features (10)
51. **Voice input/output** — Talk to the AI and hear responses (like Grok voice mode but for coding).
52. **Chat history search** — Full-text search across all conversations with filters by date, project, topic.
53. **Chat bookmarks** — Save important messages/answers for quick reference.
54. **Chat export** — Export conversations as Markdown, PDF, or share via link.
55. **Suggested questions** — AI suggests relevant follow-up questions based on context.
56. **Code snippet sharing** — Share code snippets from chat directly to files or clipboard with syntax highlighting.
57. **Interactive tutorials** — AI guides user through building features step-by-step with checkpoints.
58. **Chat templates** — Pre-built conversation templates for common tasks (debug, review, explain, refactor).
59. **Real-time collaboration** — Multiple users can join same chat session and interact with the AI together.
60. **Chat analytics** — Dashboard showing chat usage, common topics, resolution rate.

---

## C. FRONTEND — رابط کاربری وب (35 tasks)

### C1. UI/UX Polish (12)
61. **Complete RTL support** — All UI components, menus, sidebars, tooltips properly mirrored for RTL languages.
62. **i18n infrastructure** — Full internationalization system with language switcher (Persian, English, Arabic at minimum).
63. **Keyboard shortcuts system** — Comprehensive keyboard shortcuts with visual overlay (Ctrl+K search, Ctrl+/ command palette).
64. **Command palette** — VS Code-style command palette searchable from anywhere.
65. **Breadcrumb navigation** — Show current location: Project > Chat > File being discussed.
66. **Toast notification system improvement** — Categorized toasts (success/error/warning/info), persistent error toasts, action buttons.
67. **Onboarding tour** — Interactive walkthrough for new users: create project, start chat, use skills, preview site.
68. **Empty states** — Design proper empty states for every section (no chats, no projects, no plugins, etc.).
69. **Loading skeleton screens** — Replace all spinners with content-aware skeleton screens.
70. **Error pages** — Custom 404, 500, offline pages with helpful actions.
71. **Responsive sidebar** — Collapsible sidebar with mobile drawer, remembers state.
72. **Theme customization** — Beyond light/dark: accent color picker, font size, compact/comfortable density.

### C2. Chat Interface (8)
73. **Message reactions** — Like, bookmark, copy, share individual messages.
74. **Message threading** — Reply to specific messages in a conversation.
75. **Code block improvements** — Better syntax highlighting, line numbers, copy button, language label, diff view.
76. **Image preview in chat** — Click-to-zoom, gallery view for multiple images.
77. **File preview in chat** — Preview PDFs, spreadsheets, documents inline.
78. **Drag-and-drop files** — Drag files anywhere in chat to attach them.
79. **Message editing** — Edit sent messages (re-send to AI with correction).
80. **Chat search within conversation** — Search/filter within current conversation.

### C3. Workspace & Editor (8)
81. **Monaco editor improvements** — Better theme integration, minimap toggle, word wrap, font settings.
82. **Split editor view** — View two files side by side.
83. **File diff view** — Show changes made by agent as a proper diff (not just "changed" label).
84. **Terminal improvements** — Better terminal emulation, copy/paste, scrollback, search.
85. **Preview improvements** — Hot reload, responsive preview, device frame preview (iPhone/tablet).
86. **Git integration UI** — Visual git history, branch management, commit messages, diff viewer.
87. **Activity timeline** — Visual timeline of all agent actions in current session.
88. **Browser tool visualization** — Show what the agent sees when using browser tool.

### C4. Dashboard & Analytics (7)
89. **Usage dashboard** — Detailed usage breakdown: tokens, cost per model, per project, per day.
90. **Project dashboard** — Overview of all projects with stats: files, commits, last active, size.
91. **Model comparison view** — Compare model speeds, costs, capabilities side by side.
92. **Cost calculator** — Estimate cost before running a task based on complexity.
93. **Activity feed** — Global feed of recent actions across all projects.
94. **Notifications center** — In-app notifications for completed tasks, shared chats, system updates.
95. **Admin panel improvements** — Better user management, usage analytics, system health monitoring.

---

## D. MOBILE APP — اپلیکیشن موبایل (22 tasks)

### D1. Core Features (8)
96. **Offline mode** — Cache recent chats and project info for offline viewing.
97. **Push notifications** — Notify when long-running tasks complete, when shared chat has activity.
98. **Deep linking** — Open specific chats, projects, files from URLs.
99. **File manager** — Browse and manage project files from mobile.
100. **Quick actions** — iOS widget and Android shortcuts for new chat, recent projects.
101. **Biometric auth** — Face ID / fingerprint for app lock.
102. **Share extension** — Share text/images from other apps directly into Forkwise chat.
103. **Camera integration** — Take photo of whiteboard/code and send to AI for analysis.

### D2. UI/UX (8)
104. **Bottom tab navigation** — Proper bottom tab bar: Home, Chats, Projects, Settings.
105. **Swipe gestures** — Swipe to delete chats, swipe to pin, pull to refresh.
106. **Haptic feedback** — Tactile feedback on actions.
107. **Dark mode sync** — Follow system theme automatically.
108. **Adaptive layout** — iPad/tablet optimized layout with sidebar.
109. **Custom fonts** — Proper Vazirmatn font for Persian text in mobile.
110. **Code display on mobile** — Better code viewing with horizontal scroll, syntax highlighting, zoom.
111. **Voice input improvements** — Better speech-to-text with language detection.

### D3. Performance & Quality (6)
112. **App startup optimization** — Reduce cold start time to under 2 seconds.
113. **Memory management** — Handle large conversations without OOM crashes.
114. **Image caching** — Proper image cache with size limits and eviction.
115. **Network resilience** — Better handling of flaky connections, automatic retry.
116. **Crash reporting** — Integrate crash analytics (Sentry or similar).
117. **App Store optimization** — Better screenshots, description, keywords for discoverability.

---

## E. DESKTOP APP — اپلیکیشن دسکتاپ (18 tasks)

### E1. Core Features (8)
118. **Auto-update mechanism** — Silent background updates with changelog notification.
119. **System tray improvements** — Quick actions from tray: new chat, recent projects, usage meter.
120. **Multi-window support** — Open multiple chats/projects in separate windows.
121. **Local file watching** — Watch project folders for changes and sync automatically.
122. **Terminal integration** — Embedded terminal that shares context with the agent.
123. **Git GUI** — Visual git operations: commit, push, pull, branch, merge.
124. **Extension system** — Allow third-party extensions (VS Code extension marketplace-like).
125. **Clipboard integration** — Detect code on clipboard and suggest actions.

### E2. Platform Integration (6)
126. **macOS native features** — Touch Bar support, native notifications, Spotlight integration.
127. **Windows native features** — Taskbar progress, Jump Lists, Windows notifications.
128. **Linux desktop integration** — System tray, desktop file, .deb and .AppImage packages.
129. **Cross-app paste** — Paste from any editor directly into Forkwise context.
130. **Screen capture** — Built-in screen capture for sharing UI issues with AI.
131. **Drag-and-drop from OS** — Drag files from Finder/Explorer into Forkwise.

### E3. Performance & Reliability (4)
132. **Startup time optimization** — Cold start under 3 seconds.
133. **Memory usage optimization** — Keep RAM under 200MB idle.
134. **Crash recovery** — Auto-save and restore state after crash.
135. **Offline mode** — Basic functionality when server is unreachable.

---

## F. BACKEND — سرور و زیرساخت (28 tasks)

### F1. Authentication & Security (8)
136. **OAuth providers** — Add Google, GitHub, Apple sign-in alongside email/password.
137. **Session management UI** — Show active sessions, device info, revoke individual sessions.
138. **Rate limiting improvements** — Per-endpoint rate limits, graduated throttling, IP reputation.
139. **CSRF protection** — Full CSRF token implementation for all state-changing endpoints.
140. **Content Security Policy** — Proper CSP headers for the web application.
141. **Input validation hardening** — Schema validation on all API inputs, sanitization, length limits.
142. **Audit log** — Complete audit trail of all actions: file changes, settings changes, billing events.
143. **API key scoping** — API keys with specific permissions (read-only, specific projects, etc.).

### F2. Database & Performance (6)
144. **Database migration system** — Proper migration framework instead of CREATE IF NOT EXISTS.
145. **Connection pooling** — Replace single-connection SQLite with pool for concurrent access.
146. **Query optimization** — Index audit, query plan analysis, slow query logging.
147. **Caching layer** — Redis or in-memory cache for frequently accessed data (user settings, plans, models).
148. **Background job queue** — Proper job queue for email sending, cleanup tasks, analytics.
149. **Database backup system** — Automated backups with point-in-time recovery.

### F3. API & Integration (8)
150. **REST API documentation** — Auto-generated OpenAPI/Swagger docs for all endpoints.
151. **Webhook system** — Send webhooks on events (task complete, chat created, etc.).
152. **API versioning** — Version the API (v1, v2) for backward compatibility.
153. **GraphQL endpoint** — Optional GraphQL API for more flexible data fetching.
154. **MCP server improvements** — Better MCP protocol support, more tools, custom tool creation UI.
155. **Plugin marketplace** — Browsable plugin catalog with install/uninstall, ratings, descriptions.
156. **Integration templates** — Pre-built integrations: Slack, Discord, Telegram, Linear, Jira.
157. **SSE improvements** — Better event streaming: reconnection, missed event replay, heartbeat.

### F4. Infrastructure (6)
158. **CI/CD pipeline fix** — Fix RELEASES_TOKEN permissions, deploy-backend, SERVER_* secrets.
159. **Monitoring & alerting** — Application metrics, uptime monitoring, error rate alerts.
160. **Log aggregation** — Structured logging with search and analysis.
161. **Health check endpoint** — Comprehensive health check: DB, LLM providers, disk, memory.
162. **Configuration management** — Proper env-based config with validation and defaults.
163. **Docker Compose production** — Production-ready Docker setup with proper volumes, networking, secrets.

---

## G. SKILLS & TOOLS — مهارت‌ها و ابزارها (15 tasks)

### G1. Existing Skills Improvement (8)
164. **commercial-website skill RTL fix** — Skill mentions RTL but scaffold doesn't implement it; align them.
165. **fullstack-app skill testing** — Add automated testing step (not just "prove it works").
166. **frontend-design skill modernization** — Update design patterns, component examples, animation guidelines.
167. **mobile-app skill improvement** — Better React Native patterns, Expo SDK 58 compatibility.
168. **deploy skill expansion** — Support more platforms: Vercel, Netlify, Railway, Fly.io, not just manual.
169. **security-audit skill depth** — More thorough checks: OWASP Top 10, dependency audit, secrets scan.
170. **video-making skill quality** — Better transitions, animations, text effects, audio handling.
171. **data-analysis skill visualization** — Better chart generation, interactive dashboards, export options.

### G2. New Skills (7)
172. **Skill: API testing** — Comprehensive API test suite generation (unit, integration, e2e).
173. **Skill: Documentation generation** — Auto-generate docs from code (JSDoc, Swagger, README).
174. **Skill: Performance optimization** — Profile and optimize: bundle size, load time, memory usage.
175. **Skill: Accessibility audit** — Full WCAG 2.1 AA compliance check and fix.
176. **Skill: Database design** — Schema design, migration generation, seed data creation.
177. **Skill: CI/CD setup** — Generate GitHub Actions, GitLab CI, or other CI configs.
178. **Skill: i18n setup** — Set up internationalization with extraction, translation, RTL support.

---

## H. DEVOPS & PUBLISHING — انتشار و توزیع (12 tasks)

### H1. Build & Release (6)
179. **Fix desktop release pipeline** — RELEASES_TOKEN write access to forkwise-releases repo.
180. **Fix Android build pipeline** — Resolve the failing GitHub Actions run.
181. **Fix backend deployment** — Set up SERVER_* secrets for deploy-backend workflow.
182. **Automated version bumping** — Semantic versioning with changelog generation.
183. **Beta/canary release channel** — Separate beta releases for testing before stable.
184. **Release notes automation** — Auto-generate release notes from commits and PRs.

### H2. Distribution (6)
185. **Windows installer improvements** — Proper Windows installer with options, shortcuts, uninstaller.
186. **macOS notarization** — Full Apple notarization for smooth installation.
187. **Linux packages** — .deb, .rpm, .AppImage, Snap, Flatpak packages.
188. **iOS App Store submission** — Prepare and submit iOS app to App Store.
189. **Google Play Store submission** — Prepare and submit Android app to Play Store.
190. **Self-hosting documentation** — Complete guide for self-hosting Forkwise with Docker.

---

## I. SITE & MARKETING — سایت و بازاریابی (15 tasks)

### I1. Website (8)
191. **Landing page redesign** — Modern, conversion-optimized landing page with real demos.
192. **Documentation site** — Comprehensive docs: getting started, API reference, skill authoring, self-hosting.
193. **Blog/changelog** — Blog with updates, tutorials, tips, changelog.
194. **Pricing page improvement** — Interactive pricing calculator, comparison table, FAQ.
195. **Demo videos** — Short demo videos for each major feature on the landing page.
196. **Testimonials/case studies** — Showcase real projects built with Forkwise.
197. **Persian landing page** — Full Persian version of the marketing site.
198. **SEO optimization** — Proper meta tags, structured data, sitemap, robots.txt, page speed.

### I2. Community & Growth (7)
199. **Discord/community server** — Community space for users, support, feature requests.
200. **Open source strategy** — Decide what to open source, set up contributor guidelines.
201. **Plugin developer docs** — Guide for building and publishing Forkwise plugins.
202. **Skill sharing platform** — Users can share and discover community-made skills.
203. **Referral system** — Invite friends, get credits.
204. **Feedback widget** — In-app feedback collection with screenshots.
205. **Status page** — Public status page showing system health.

---

## J. COMPETITION FEATURES — ویژگی‌های رقابتی (20 tasks)

### J1. Features leading coding agents have (10)
206. **Artifacts-like section** — Rich output rendering: HTML previews, interactive components, documents.
207. **Extended thinking display** — Show model's reasoning process visually.
208. **Parallel tool execution** — Run multiple tools simultaneously when they're independent.
209. **MCP server ecosystem** — Support for Model Context Protocol with server registry.
210. **Git worktree support** — Isolated worktrees for parallel agent work without conflicts.
211. **Checkpoints with rollback** — Full checkpoint/restore with git for reverting agent changes.
212. **Context window visualization** — Show how much context is used, what's cached, what's compacted.
213. **Tool permission system** — Granular per-tool permission controls for the agent.
214. **Background task support** — Tasks that run in background and notify when complete.
215. **Cost tracking per task** — Show exact cost breakdown for each task (tokens in/out × price).

### J2. Features Competitors Have (10)
216. **Real-time code streaming** — Stream code as it's generated, like Cursor's fast apply.
217. **Multi-file editing** — Edit multiple files in one step with coordinated changes.
218. **Code search across projects** — Search code across all user's projects, not just current one.
219. **AI-powered git commit messages** — Auto-generate meaningful commit messages from changes.
220. **Code completion API** — LSP-compatible code completion for external editors.
221. **Automated test generation** — Generate tests for existing code automatically.
222. **Dependency update bot** — Automated dependency updates with compatibility checks.
223. **Code metrics dashboard** — Track code quality metrics over time per project.
224. **Collaborative editing** — Real-time collaborative editing (like Google Docs for code).
225. **Custom model fine-tuning** — Allow users to fine-tune models on their codebase.

---

## K. DATA & ANALYTICS — داده و تحلیل (8 tasks)

226. **User analytics dashboard** — Track user engagement, retention, feature usage.
227. **Model performance tracking** — Track model success rates, speed, cost per model.
228. **Error analytics** — Aggregate and analyze agent errors, failure patterns.
229. **A/B testing framework** — Test different prompts, skills, UI changes.
230. **Usage prediction** — Predict user's monthly usage and suggest optimal plan.
231. **Quality scoring** — Score generated code quality automatically.
232. **Benchmark suite** — Standardized benchmarks: SWE-bench, HumanEval, custom tasks.
233. **Feedback loop** — Use user edits of generated code to improve prompts.

---

## L. A-ISPC COMPETITION — مسابقه (5 tasks)

234. **Competition demo setup** — Polished demo environment for A-ISPC judges.
235. **Benchmark results** — Run and document performance on standard coding benchmarks.
236. **Comparison document** — Side-by-side comparison with other leading coding agents (Cursor, Windsurf and others).
237. **Video presentation** — Professional demo video for competition submission.
238. **Technical paper** — Document architecture, innovations, and results.

---

## PRIORITY ORDER

### 🔴 P0 — Ship Blockers (do first)
- #158 CI/CD pipeline fix
- #179 Fix desktop release pipeline
- #180 Fix Android build pipeline
- #181 Fix backend deployment
- #1 RTL scaffold variant
- #13 RTL-specific weblint checks
- #23 Sitecheck RTL layout verification
- #61 Complete RTL support in frontend
- #164 commercial-website skill RTL fix

### 🟠 P1 — Core Quality (week 1-2)
- #43-50 Conversational AI core
- #33-42 Agent intelligence improvements
- #3 Scaffold CSS logical properties
- #14-22 Weblint new rules
- #62 i18n infrastructure
- #67 Onboarding tour
- #136 OAuth providers

### 🟡 P2 — Feature Completeness (week 2-4)
- #63-72 UI/UX polish
- #73-80 Chat interface improvements
- #81-88 Workspace improvements
- #96-103 Mobile core features
- #118-125 Desktop core features
- #144-149 Database improvements
- #206 Artifacts-like section

### 🟢 P3 — Competitive Edge (week 4-8)
- #51-60 Advanced chat features
- #89-95 Dashboard & analytics
- #104-117 Mobile polish
- #126-135 Desktop polish
- #150-163 Backend infrastructure
- #172-178 New skills
- #191-205 Site & marketing
- #216-225 Competitor features
- #226-233 Data & analytics

### 🔵 P4 — Competition & Polish (week 8+)
- #185-190 Distribution
- #234-238 A-ISPC competition

---

**Total: 238 tasks**
**Estimated effort: 3-6 months for a solo developer, 4-8 weeks for a team of 4-5**
