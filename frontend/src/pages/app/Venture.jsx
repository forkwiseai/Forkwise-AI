import { useCallback, useEffect, useMemo, useState } from "react"
import { Link, useNavigate, useParams } from "react-router-dom"
import { Check, ChevronLeft, Play, Plus, Rocket, ShieldAlert, Trash2, X } from "lucide-react"
import { api } from "../../lib/api"
import { useStore } from "../../lib/store"
import { Badge, Button, Card, Dialog, Empty, Field, Input, Meter, PageHeader, Skeleton, Switch, Tabs, Textarea, useConfirm } from "../../dash/kit"

// Forkwise Venture: agents run the work, the owner decides about money and anything public.

const STATUS_TONE = { pending: "warn", approved: "ok", rejected: "danger", done: "neutral" }

function money(cents, currency) {
  const value = (cents || 0) / 100
  return value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " " + (currency || "USD")
}

function toCents(text) {
  const value = parseFloat(String(text).replace(/,/g, ""))
  return Number.isFinite(value) && value > 0 ? Math.round(value * 100) : 0
}

function ago(seconds) {
  const diff = Date.now() / 1000 - seconds
  if (diff < 3600) return Math.max(1, Math.floor(diff / 60)) + "m ago"
  if (diff < 86400) return Math.floor(diff / 3600) + "h ago"
  return Math.floor(diff / 86400) + "d ago"
}

function Pipeline({ stages, current, plan }) {
  const at = stages.findIndex((item) => item.key === current)
  return (
    <ol className="fw-vn-pipe">
      {stages.map((item, index) => {
        const state = index < at ? "done" : index === at ? "now" : "todo"
        return (
          <li key={item.key} className={"is-" + state} title={item.goal}>
            <span className="fw-vn-dot">{state === "done" ? <Check size={12} /> : index + 1}</span>
            <span className="fw-vn-pipe-title">{item.title}</span>
            <span className="fw-vn-pipe-role">{item.role}</span>
          </li>
        )
      })}
    </ol>
  )
}

function NewVenture({ open, onClose, onCreated }) {
  const { toast } = useStore()
  const [name, setName] = useState("")
  const [idea, setIdea] = useState("")
  const [budget, setBudget] = useState("")
  const [currency, setCurrency] = useState("USD")
  const [start, setStart] = useState(true)
  const [busy, setBusy] = useState(false)

  async function create(event) {
    event.preventDefault()
    setBusy(true)
    try {
      const data = await api.post("/api/ventures", { name, idea, budget_cents: toCents(budget), currency, start })
      setName("")
      setIdea("")
      setBudget("")
      onCreated(data)
    } catch (problem) {
      toast(problem.message, "error")
    }
    setBusy(false)
  }

  return (
    <Dialog open={open} onClose={onClose} title="Start a venture" description="Describe the idea. The team checks that people really want it before anything is built or spent."
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" loading={busy} onClick={create} disabled={!name.trim() || !idea.trim()}>Start</Button></>}>
      <form className="fw-vn-form" onSubmit={create}>
        <Field label="Name"><Input value={name} onChange={(event) => setName(event.target.value)} placeholder="Soy candles for small flats" maxLength={80} autoFocus /></Field>
        <Field label="The idea" hint="Who it is for and what you would sell, in a few sentences."><Textarea rows={4} value={idea} onChange={(event) => setIdea(event.target.value)} placeholder="Hand poured soy candles for people in rented flats, sold online, 15 to 25 per candle." /></Field>
        <div className="fw-vn-two">
          <Field label="Budget you can afford to lose" hint="Nothing is spent without your approval."><Input value={budget} onChange={(event) => setBudget(event.target.value)} inputMode="decimal" placeholder="500" /></Field>
          <Field label="Currency"><Input value={currency} onChange={(event) => setCurrency(event.target.value.toUpperCase().slice(0, 4))} /></Field>
        </div>
        <label className="fw-vn-start"><Switch checked={start} onChange={setStart} /> <span>Let the team start researching now</span></label>
      </form>
    </Dialog>
  )
}

function List() {
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [open, setOpen] = useState(false)
  const { toast } = useStore()

  useEffect(() => {
    api.get("/api/ventures").then(setData).catch((problem) => { toast(problem.message, "error"); setData({ ventures: [], stages: [] }) })
  }, [])

  function created(venture) {
    setOpen(false)
    navigate("/app/venture/" + venture.id)
  }

  return (
    <div className="fw-page">
      <PageHeader title={<>Venture <Badge tone="warn">Beta</Badge></>} description="Start a real business and let a team of agents run it. They research, build, sell and report every week. You decide about money, public posts and anything legal."
        actions={<Button variant="primary" icon={Plus} onClick={() => setOpen(true)}>New venture</Button>} />
      {data === null && <Skeleton lines={4} />}
      {data && data.ventures.length === 0 && (
        <Empty icon={Rocket} title="No venture yet" text="Say what you would like to sell. The team first checks that there is real demand and that the maths works, and it tells you to stop if not."
          action={<Button variant="primary" icon={Plus} onClick={() => setOpen(true)}>Start one</Button>} />
      )}
      {data && data.ventures.length > 0 && (
        <div className="fw-vn-grid">
          {data.ventures.map((item) => (
            <Link key={item.id} to={"/app/venture/" + item.id} className="fw-vn-card">
              <div className="fw-vn-card-top">
                <strong>{item.name}</strong>
                {item.waiting > 0 ? <Badge tone="warn" dot>{item.waiting} waiting for you</Badge> : item.status !== "active" ? <Badge>{item.status}</Badge> : null}
              </div>
              <p>{item.idea}</p>
              <Pipeline stages={data.stages} current={item.stage} plan={item.plan} />
              <div className="fw-vn-budget">
                <span>{money(item.money.spent, item.currency)} spent</span>
                <span>{money(item.money.left, item.currency)} left</span>
              </div>
              <Meter value={item.money.spent + item.money.waiting} max={item.money.budget} />
            </Link>
          ))}
        </div>
      )}
      <NewVenture open={open} onClose={() => setOpen(false)} onCreated={created} />
    </div>
  )
}

function Approvals({ data, reload }) {
  const { toast } = useStore()
  const [busy, setBusy] = useState("")
  const history = data.log.filter((item) => item.status === "approved" || item.status === "rejected")

  async function decide(item, approve) {
    setBusy(item.id)
    try {
      await api.post("/api/ventures/" + data.id + "/decide/" + item.id, { approve })
      reload()
    } catch (problem) {
      toast(problem.message, "error")
    }
    setBusy("")
  }

  return (
    <div className="fw-vn-stack">
      <Card title="Waiting for you" description="The team can only ask. Nothing is spent, posted, sent or signed until you approve it here.">
        {data.waiting.length === 0 && <p className="fw-vn-muted">Nothing is waiting.</p>}
        {data.waiting.map((item) => (
          <div key={item.id} className="fw-vn-ask">
            <div className="fw-vn-ask-head">
              <Badge tone="warn">{item.kind}</Badge>
              <strong>{item.title}</strong>
              {item.amount_cents > 0 && <span className="fw-vn-amount">{money(item.amount_cents, data.currency)}</span>}
            </div>
            {item.detail && <pre className="fw-vn-detail">{item.detail}</pre>}
            <div className="fw-vn-ask-actions">
              <Button size="sm" variant="primary" icon={Check} loading={busy === item.id} onClick={() => decide(item, true)}>Approve</Button>
              <Button size="sm" icon={X} onClick={() => decide(item, false)}>Reject</Button>
            </div>
          </div>
        ))}
      </Card>
      {history.length > 0 && (
        <Card title="Decided">
          {history.slice(0, 30).map((item) => (
            <div key={item.id} className="fw-vn-line">
              <Badge tone={STATUS_TONE[item.status]}>{item.status}</Badge>
              <span>{item.kind}: {item.title}</span>
              {item.amount_cents > 0 && <span className="fw-vn-amount">{money(item.amount_cents, data.currency)}</span>}
              <time>{ago(item.decided_at || item.created_at)}</time>
            </div>
          ))}
        </Card>
      )}
    </div>
  )
}

function Numbers({ data, reload }) {
  const { toast } = useStore()
  const [form, setForm] = useState({ visitors: "", leads: "", orders: "", revenue: "" })
  const [busy, setBusy] = useState(false)
  const report = data.report

  async function save(event) {
    event.preventDefault()
    setBusy(true)
    try {
      const body = {}
      if (form.visitors !== "") body.visitors = parseInt(form.visitors, 10) || 0
      if (form.leads !== "") body.leads = parseInt(form.leads, 10) || 0
      if (form.orders !== "") body.orders = parseInt(form.orders, 10) || 0
      if (form.revenue !== "") body.revenue_cents = toCents(form.revenue)
      await api.post("/api/ventures/" + data.id + "/metrics", body)
      setForm({ visitors: "", leads: "", orders: "", revenue: "" })
      reload()
    } catch (problem) {
      toast(problem.message, "error")
    }
    setBusy(false)
  }

  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value })
  const tiles = [
    ["Visitors", report.week.visitors], ["Leads", report.week.leads], ["Orders", report.week.orders],
    ["Revenue", money(report.week.revenue_cents, data.currency)], ["Spent", money(report.spent_week, data.currency)], ["Net", money(report.net_week, data.currency)],
  ]
  return (
    <div className="fw-vn-stack">
      <Card title="This week" description={report.conversion_pct !== null ? report.conversion_pct + "% of visitors ordered" : "Add real numbers; nothing here is estimated."}>
        <div className="fw-vn-tiles">{tiles.map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
      </Card>
      <Card title="Add numbers" description="Only what you can really read from your shop, page or bank. Totals add up over the week.">
        <form className="fw-vn-numbers" onSubmit={save}>
          <Field label="Visitors"><Input inputMode="numeric" value={form.visitors} onChange={set("visitors")} /></Field>
          <Field label="Leads"><Input inputMode="numeric" value={form.leads} onChange={set("leads")} /></Field>
          <Field label="Orders"><Input inputMode="numeric" value={form.orders} onChange={set("orders")} /></Field>
          <Field label={"Revenue (" + data.currency + ")"}><Input inputMode="decimal" value={form.revenue} onChange={set("revenue")} /></Field>
          <Button type="submit" variant="primary" loading={busy}>Save</Button>
        </form>
      </Card>
    </div>
  )
}

function Calculators({ data }) {
  const { toast } = useStore()
  const [price, setPrice] = useState("")
  const [cost, setCost] = useState("")
  const [fee, setFee] = useState("3")
  const [ads, setAds] = useState("")
  const [fixed, setFixed] = useState("")
  const [units, setUnits] = useState("")
  const [out, setOut] = useState(null)
  const [text, setText] = useState("")
  const [copy, setCopy] = useState(null)

  async function calc() {
    try {
      setOut(await api.post("/api/ventures/economics", {
        price_cents: toCents(price), unit_cost_cents: toCents(cost), fee_pct: parseFloat(fee) || 0, acquisition_cents: toCents(ads),
        fixed_monthly_cents: toCents(fixed), budget_cents: data.money.budget, units_per_month: parseInt(units, 10) || 0,
      }))
    } catch (problem) {
      toast(problem.message, "error")
    }
  }

  async function check() {
    try {
      setCopy(await api.post("/api/ventures/check-copy", { text }))
    } catch (problem) {
      toast(problem.message, "error")
    }
  }

  return (
    <div className="fw-vn-stack">
      <Card title="Does the maths work?" description="Price, costs and what one customer costs you. It tells you the truth before you spend.">
        <div className="fw-vn-numbers">
          <Field label="Price"><Input inputMode="decimal" value={price} onChange={(event) => setPrice(event.target.value)} /></Field>
          <Field label="Cost of one unit"><Input inputMode="decimal" value={cost} onChange={(event) => setCost(event.target.value)} /></Field>
          <Field label="Fees %"><Input inputMode="decimal" value={fee} onChange={(event) => setFee(event.target.value)} /></Field>
          <Field label="Ad cost per sale"><Input inputMode="decimal" value={ads} onChange={(event) => setAds(event.target.value)} /></Field>
          <Field label="Fixed costs a month"><Input inputMode="decimal" value={fixed} onChange={(event) => setFixed(event.target.value)} /></Field>
          <Field label="Sales a month"><Input inputMode="numeric" value={units} onChange={(event) => setUnits(event.target.value)} /></Field>
          <Button variant="primary" onClick={calc}>Calculate</Button>
        </div>
        {out && (
          <div className="fw-vn-result">
            <div className="fw-vn-tiles">
              <div><span>Margin</span><strong>{money(out.margin, data.currency)} ({out.margin_pct}%)</strong></div>
              <div><span>Profit per sale</span><strong>{money(out.profit_per_sale, data.currency)}</strong></div>
              <div><span>Break-even a month</span><strong>{out.breakeven_units_per_month === null ? "never" : out.breakeven_units_per_month + " sales"}</strong></div>
              <div><span>Sales to earn the budget back</span><strong>{out.units_to_recoup_budget === null ? "never" : out.units_to_recoup_budget}</strong></div>
            </div>
            {out.warnings.map((warning) => <p key={warning} className="fw-vn-warn"><ShieldAlert size={14} /> {warning}</p>)}
          </div>
        )}
      </Card>
      <Card title="Is this text honest?" description="Fake reviews, income promises, false scarcity and medical claims are caught before anything goes public.">
        <Textarea rows={4} value={text} onChange={(event) => setText(event.target.value)} placeholder="Paste a post, an ad or a product description." />
        <div className="fw-vn-row"><Button variant="primary" onClick={check} disabled={!text.trim()}>Check</Button></div>
        {copy && (copy.issues.length === 0
          ? <p className="fw-vn-ok"><Check size={14} /> Nothing risky found.</p>
          : copy.issues.map((issue, index) => <p key={index} className={issue.level === "high" ? "fw-vn-warn" : "fw-vn-muted"}><ShieldAlert size={14} /> <strong>{issue.found}</strong>: {issue.fix}</p>))}
      </Card>
    </div>
  )
}

function Overview({ data, reload }) {
  const { toast } = useStore()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const stage = data.stages.find((item) => item.key === data.stage) || data.stages[0]
  const verdict = data.plan.verdict
  const econ = data.plan.economics
  const report = data.report

  async function work() {
    setBusy(true)
    try {
      const out = await api.post("/api/ventures/" + data.id + "/work")
      navigate("/app/c/" + out.chat_id)
    } catch (problem) {
      toast(problem.message, "error")
    }
    setBusy(false)
  }

  async function autopilot(on) {
    try {
      await api.post("/api/ventures/" + data.id + "/autopilot", { on, tz_offset: -new Date().getTimezoneOffset(), at_time: "09:00" })
      toast(on ? "Weekly review is on. It runs every Monday." : "Weekly review is off.", "ok")
      reload()
    } catch (problem) {
      toast(problem.message, "error")
    }
  }

  const scheduleOn = Boolean(data.schedule_id) && data.log.some((item) => item.title === "Weekly review switched on")

  return (
    <div className="fw-vn-stack">
      {report.flags.length > 0 && (
        <div className="fw-vn-flags">{report.flags.map((flag) => <p key={flag}><ShieldAlert size={14} /> {flag}</p>)}</div>
      )}
      <Card title={"Now: " + stage.title + " (" + stage.role + ")"} description={stage.goal}
        action={<Button variant="primary" icon={Play} loading={busy} onClick={work} disabled={data.status !== "active"}>Work on this now</Button>}>
        <div className="fw-vn-body">
          <h5>The team delivers</h5>
          <ul>{stage.deliver.map((text) => <li key={text}>{text}</li>)}</ul>
          <h5>Gate before the next step</h5>
          <p>{stage.gate}</p>
          {data.plan.next && data.plan.next.length > 0 && <><h5>Next actions</h5><ul>{data.plan.next.map((text) => <li key={text}>{text}</li>)}</ul></>}
        </div>
      </Card>
      {verdict && (
        <Card title={"Idea scorecard: " + verdict.score + " / 10, " + verdict.verdict} description="From the evidence the team found. A low score means stop, and that is a good result.">
          <div className="fw-vn-body">
            <div className="fw-vn-bars">
              {Object.keys(verdict.scores).map((key) => <div key={key}><span>{key}</span><Meter value={verdict.scores[key]} max={10} /><b>{verdict.scores[key]}</b></div>)}
            </div>
            {verdict.reasons.map((text) => <p key={text} className="fw-vn-muted">{text}</p>)}
            {verdict.evidence.length > 0 && <><h5>Evidence</h5><ul>{verdict.evidence.map((text) => <li key={text}>{text}</li>)}</ul></>}
          </div>
        </Card>
      )}
      {econ && (
        <Card title={"Unit economics: " + econ.margin_pct + "% margin"} description={"Profit per sale after fees and getting the customer: " + money(econ.profit_per_sale, data.currency)}>
          <div className="fw-vn-body">{econ.warnings.map((text) => <p key={text} className="fw-vn-warn"><ShieldAlert size={14} /> {text}</p>)}</div>
        </Card>
      )}
      <Card title="Weekly review" description="Every Monday the team reads the numbers, does the week's work and writes you a report. It can only propose; you decide."
        action={<Switch checked={scheduleOn} onChange={autopilot} label="Weekly review" />} />
    </div>
  )
}

function Activity({ data }) {
  return (
    <Card title="Everything the team did">
      {data.log.map((item) => (
        <div key={item.id} className="fw-vn-line">
          <Badge tone={STATUS_TONE[item.status] || "neutral"}>{item.kind}</Badge>
          <span><strong>{item.title}</strong>{item.detail ? " - " + item.detail.slice(0, 160) : ""}</span>
          <time>{ago(item.created_at)}</time>
        </div>
      ))}
    </Card>
  )
}

function Detail({ id }) {
  const navigate = useNavigate()
  const { toast } = useStore()
  const confirm = useConfirm()
  const [data, setData] = useState(null)
  const [tab, setTab] = useState("overview")

  const reload = useCallback(() => {
    api.get("/api/ventures/" + id).then(setData).catch((problem) => { toast(problem.message, "error"); navigate("/app/venture") })
  }, [id])

  useEffect(() => { reload() }, [reload])
  useEffect(() => {
    const timer = setInterval(reload, 20000)
    return () => clearInterval(timer)
  }, [reload])

  async function remove() {
    const ok = await confirm({ title: "Delete this venture?", text: "Its plan, numbers and history are removed. This cannot be undone.", confirmLabel: "Delete", danger: true })
    if (!ok) return
    await api.del("/api/ventures/" + id)
    navigate("/app/venture")
  }

  async function setStatus(status) {
    try {
      setData(await api.patch("/api/ventures/" + id, { status }))
    } catch (problem) {
      toast(problem.message, "error")
    }
  }

  const tabs = useMemo(() => data ? [
    { value: "overview", label: "Overview" },
    { value: "approvals", label: data.waiting.length ? "Approvals (" + data.waiting.length + ")" : "Approvals" },
    { value: "numbers", label: "Numbers" },
    { value: "tools", label: "Check" },
    { value: "activity", label: "Activity" },
  ] : [], [data])

  if (!data) return <div className="fw-page"><Skeleton lines={6} /></div>
  return (
    <div className="fw-page">
      <PageHeader title={<>{data.name} <Badge tone="warn">Beta</Badge></>} description={data.idea}
        back={<Link to="/app/venture" className="fw-vn-back"><ChevronLeft size={14} /> All ventures</Link>}
        actions={<>
          {data.status === "active" ? <Button onClick={() => setStatus("paused")}>Pause</Button> : <Button onClick={() => setStatus("active")}>Resume</Button>}
          <Button icon={Trash2} onClick={remove}>Delete</Button>
        </>} />
      <Pipeline stages={data.stages} current={data.stage} plan={data.plan} />
      <div className="fw-vn-budgetbar">
        <div><span>Budget</span><strong>{money(data.money.budget, data.currency)}</strong></div>
        <div><span>Approved spend</span><strong>{money(data.money.spent, data.currency)}</strong></div>
        <div><span>Waiting</span><strong>{money(data.money.waiting, data.currency)}</strong></div>
        <div><span>Left</span><strong>{money(data.money.left, data.currency)}</strong></div>
        <div><span>Net so far</span><strong>{money(data.report.net_all, data.currency)}</strong></div>
      </div>
      <Tabs value={tab} onChange={setTab} tabs={tabs} />
      {tab === "overview" && <Overview data={data} reload={reload} />}
      {tab === "approvals" && <Approvals data={data} reload={reload} />}
      {tab === "numbers" && <Numbers data={data} reload={reload} />}
      {tab === "tools" && <Calculators data={data} />}
      {tab === "activity" && <Activity data={data} />}
    </div>
  )
}

export default function Venture() {
  const { ventureId } = useParams()
  const navigate = useNavigate()
  const [allowed, setAllowed] = useState(null)
  useEffect(() => {
    api.get("/api/ventures/beta").then((data) => {
      if (data.enabled) setAllowed(true)
      else navigate("/app", { replace: true })
    }).catch(() => navigate("/app", { replace: true }))
  }, [])
  if (!allowed) return null
  return ventureId ? <Detail key={ventureId} id={ventureId} /> : <List />
}
