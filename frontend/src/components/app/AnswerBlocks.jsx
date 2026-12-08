import { createContext, useContext, useMemo } from "react"
import { AlertTriangle, ArrowUpRight, CheckCircle2, Info, Lightbulb } from "lucide-react"

// Rich blocks inside an answer, written by the model as fenced blocks (```buttons, ```callout, ```stats,
// ```steps, ```chart, ```cards). Each one degrades to its raw text while it is still streaming or if it is
// malformed, so a half-written block never breaks the answer.
export const AnswerContext = createContext({ send: null })
export const BLOCKS = new Set(["buttons", "callout", "stats", "steps", "chart", "cards"])

function lines(text) {
  return String(text || "").split("\n").map((line) => line.trim()).filter(Boolean)
}

function parseJson(text) {
  try {
    return JSON.parse(text)
  } catch {
    return null
  }
}

function Buttons({ text }) {
  const { send } = useContext(AnswerContext)
  const items = lines(text).map((line) => {
    const [label, ...rest] = line.replace(/^[-*]\s*/, "").split("|")
    return { label: label.trim(), message: (rest.join("|").trim() || label.trim()) }
  }).filter((item) => item.label).slice(0, 6)
  return (
    <div className="fw-ab-buttons" dir="auto">
      {items.map((item, index) => (
        <button key={index} type="button" className="fw-ab-button" disabled={!send} onClick={() => send && send(item.message)} title={item.message}>
          <span dir="auto">{item.label}</span><ArrowUpRight size={13} />
        </button>
      ))}
    </div>
  )
}

const CALLOUTS = { tip: [Lightbulb, "tip"], note: [Info, "note"], warning: [AlertTriangle, "warning"], success: [CheckCircle2, "success"] }

function Callout({ text }) {
  const all = lines(text)
  const kind = CALLOUTS[(all[0] || "").toLowerCase().replace(/[:\s]/g, "")] ? all.shift().toLowerCase().replace(/[:\s]/g, "") : "note"
  const [Icon] = CALLOUTS[kind]
  return (
    <div className={"fw-ab-callout is-" + kind} dir="auto">
      <Icon size={16} />
      <div>{all.map((line, index) => <p key={index} dir="auto">{line}</p>)}</div>
    </div>
  )
}

function Stats({ text }) {
  const items = lines(text).map((line) => line.replace(/^[-*]\s*/, "").split(":").map((part) => part.trim())).filter((parts) => parts.length >= 2).slice(0, 8)
  return (
    <div className="fw-ab-stats">
      {items.map(([label, value, ...note], index) => (
        <div key={index} className="fw-ab-stat" dir="auto">
          <span className="fw-ab-stat-label">{label}</span>
          <strong className="fw-ab-stat-value">{value}</strong>
          {note.length > 0 && <span className="fw-ab-stat-note">{note.join(":")}</span>}
        </div>
      ))}
    </div>
  )
}

function Steps({ text }) {
  const items = lines(text).map((line) => line.replace(/^(\d+[.)]|[-*])\s*/, ""))
  return (
    <ol className="fw-ab-steps" dir="auto">
      {items.map((item, index) => <li key={index}><span className="fw-ab-step-n">{index + 1}</span><span dir="auto">{item}</span></li>)}
    </ol>
  )
}

function chartData(text) {
  const json = parseJson(text)
  if (json && Array.isArray(json.labels) && Array.isArray(json.series)) return json
  const rows = lines(text).map((line) => line.split(":")).filter((parts) => parts.length >= 2 && !isNaN(parseFloat(parts[parts.length - 1])))
  if (rows.length < 2) return null
  return { type: "bar", labels: rows.map((parts) => parts.slice(0, -1).join(":").trim()), series: [{ name: "", values: rows.map((parts) => parseFloat(parts[parts.length - 1])) }] }
}

const COLORS = ["var(--accent)", "#22c55e", "#f59e0b", "#ef4444", "#06b6d4", "#a855f7"]

function Chart({ text }) {
  const data = useMemo(() => chartData(text), [text])
  if (!data) return <pre className="fw-ab-raw">{text}</pre>
  const width = 640, height = 260, left = 44, bottom = 34, top = 16
  const all = data.series.flatMap((series) => series.values.map(Number)).filter((v) => !isNaN(v))
  // Round the axis to a tidy step (1, 2, 2.5 or 5 times a power of ten) so ticks read 0, 100, 200, not 72.5.
  const rawMax = Math.max(...all, 0) || 1
  const rawMin = Math.min(...all, 0)
  const rough = (rawMax - rawMin) / 4 || 1
  const power = Math.pow(10, Math.floor(Math.log10(rough)))
  const step = [1, 2, 2.5, 5, 10].map((k) => k * power).find((k) => k >= rough) || rough
  const max = Math.ceil(rawMax / step) * step
  const min = Math.floor(rawMin / step) * step
  const span = max - min || 1
  const y = (v) => top + (height - top - bottom) * (1 - (v - min) / span)
  const n = data.labels.length
  const slot = (width - left - 8) / Math.max(1, n)
  const ticks = []
  for (let v = min; v <= max + step / 2; v += step) ticks.push(v)
  const fmt = (v) => (Math.abs(v) >= 1e6 ? (v / 1e6).toFixed(1) + "M" : Math.abs(v) >= 1e3 ? (v / 1e3).toFixed(1) + "k" : String(Math.round(v * 100) / 100))
  return (
    <figure className="fw-ab-chart" dir="ltr">
      {data.title && <figcaption dir="auto">{data.title}</figcaption>}
      <svg viewBox={"0 0 " + width + " " + height} role="img" aria-label={data.title || "chart"}>
        {ticks.map((v, i) => (
          <g key={i}>
            <line x1={left} x2={width - 4} y1={y(v)} y2={y(v)} className="fw-ab-grid" />
            <text x={left - 6} y={y(v) + 4} textAnchor="end" className="fw-ab-axis">{fmt(v)}</text>
          </g>
        ))}
        {data.type === "line"
          ? data.series.map((series, s) => (
              <polyline key={s} fill="none" stroke={COLORS[s % COLORS.length]} strokeWidth="2.5" strokeLinejoin="round"
                points={series.values.map((v, i) => (left + slot * (i + 0.5)) + "," + y(Number(v))).join(" ")} />
            ))
          : data.series.map((series, s) => series.values.map((v, i) => {
              const w = (slot * 0.7) / data.series.length
              const x = left + slot * i + slot * 0.15 + w * s
              const top_ = y(Math.max(0, Number(v)))
              return <rect key={s + "-" + i} x={x} y={top_} width={Math.max(2, w - 2)} height={Math.max(1, Math.abs(y(Number(v)) - y(0)))} rx="3" fill={COLORS[s % COLORS.length]} />
            }))}
        {data.labels.map((label, i) => (
          <text key={i} x={left + slot * (i + 0.5)} y={height - 12} textAnchor="middle" className="fw-ab-axis">{String(label).slice(0, 14)}</text>
        ))}
      </svg>
      {data.series.length > 1 && (
        <div className="fw-ab-legend">{data.series.map((series, s) => <span key={s}><i style={{ background: COLORS[s % COLORS.length] }} />{series.name}</span>)}</div>
      )}
    </figure>
  )
}

function Cards({ text }) {
  const items = parseJson(text)
  if (!Array.isArray(items)) return <pre className="fw-ab-raw">{text}</pre>
  return (
    <div className="fw-ab-cards">
      {items.slice(0, 8).map((item, index) => {
        const inner = (
          <>
            <strong dir="auto">{item.title}</strong>
            {item.text && <span dir="auto">{item.text}</span>}
            {item.link && <em>{String(item.link).replace(/^https?:\/\//, "").split("/")[0]}</em>}
          </>
        )
        return item.link && /^https?:\/\//.test(item.link)
          ? <a key={index} className="fw-ab-card" href={item.link} target="_blank" rel="noreferrer noopener">{inner}</a>
          : <div key={index} className="fw-ab-card">{inner}</div>
      })}
    </div>
  )
}

const VIEWS = { buttons: Buttons, callout: Callout, stats: Stats, steps: Steps, chart: Chart, cards: Cards }

export default function AnswerBlock({ kind, text }) {
  const View = VIEWS[kind]
  return View ? <View text={text} /> : null
}
