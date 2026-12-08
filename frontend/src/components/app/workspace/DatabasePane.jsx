import { useEffect, useState } from "react"
import { ChevronLeft, ChevronRight, Database, Key, Link2, RefreshCw, Search, Table2 } from "lucide-react"
import { api } from "../../../lib/api"

// The project's SQLite databases: structure on the left (tables, columns, keys, links between tables),
// the rows of the chosen table on the right, with search and paging. Read only.
export default function DatabasePane({ wid, refreshKey }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState("")
  const [pick, setPick] = useState(null)
  const [rows, setRows] = useState(null)
  const [offset, setOffset] = useState(0)
  const [search, setSearch] = useState("")
  const [query, setQuery] = useState("")
  const limit = 50

  function load() {
    setError("")
    api.get("/api/ws/" + wid + "/databases").then((result) => {
      setData(result.databases)
      if (!pick && result.databases[0] && result.databases[0].tables[0]) setPick({ file: result.databases[0].file, table: result.databases[0].tables[0].name })
    }).catch((problem) => setError(problem.message))
  }

  useEffect(() => { load() }, [wid, refreshKey])

  useEffect(() => {
    if (!pick) return
    setRows(null)
    const params = "file=" + encodeURIComponent(pick.file) + "&table=" + encodeURIComponent(pick.table) + "&offset=" + offset + "&limit=" + limit + "&search=" + encodeURIComponent(query)
    api.get("/api/ws/" + wid + "/databases/rows?" + params).then(setRows).catch((problem) => setRows({ error: problem.message }))
  }, [pick && pick.file, pick && pick.table, offset, query, refreshKey])

  if (error) return <div className="fw-empty-small">{error}</div>
  if (!data) return <div className="fw-empty-small">Looking for databases…</div>
  if (data.length === 0) return (
    <div className="fw-db-empty">
      <Database size={22} />
      <p>No database in this project yet.</p>
      <span>SQLite files (.db, .sqlite) appear here with their tables and rows as soon as the app creates them.</span>
    </div>
  )
  const table = pick && (data.find((db) => db.file === pick.file) || { tables: [] }).tables.find((t) => t.name === pick.table)

  return (
    <div className="fw-db">
      <div className="fw-db-side">
        <div className="fw-db-side-head"><span>Structure</span><button type="button" className="fw-iconbtn fw-iconbtn-sm" onClick={load} title="Reload" aria-label="Reload"><RefreshCw size={13} /></button></div>
        {data.map((db) => (
          <div key={db.file} className="fw-db-file">
            <div className="fw-db-file-name" title={db.file}><Database size={13} />{db.file}</div>
            {db.error && <div className="fw-db-error">{db.error}</div>}
            {db.tables.map((t) => (
              <button key={t.name} type="button" className={"fw-db-table" + (pick && pick.file === db.file && pick.table === t.name ? " is-active" : "")} onClick={() => { setPick({ file: db.file, table: t.name }); setOffset(0); setSearch(""); setQuery("") }}>
                <Table2 size={13} /><span>{t.name}</span><em>{t.rows}</em>
              </button>
            ))}
          </div>
        ))}
        {table && (
          <div className="fw-db-columns">
            {table.columns.map((c) => {
              const link = table.links.find((l) => l.from === c.name)
              return (
                <div key={c.name} className="fw-db-column">
                  {c.pk ? <Key size={11} /> : link ? <Link2 size={11} /> : <span className="fw-db-dot" />}
                  <span className="fw-mono">{c.name}</span>
                  <em>{c.type.toLowerCase()}{link ? " → " + link.table + "." + link.to : ""}</em>
                </div>
              )
            })}
          </div>
        )}
      </div>
      <div className="fw-db-main">
        <form className="fw-db-tools" onSubmit={(event) => { event.preventDefault(); setOffset(0); setQuery(search) }}>
          <Search size={13} />
          <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder={table ? "Search " + table.name : "Search"} />
          {rows && rows.total !== undefined && (
            <span className="fw-db-paging">
              {rows.total === 0 ? "0 rows" : (offset + 1) + "–" + Math.min(offset + limit, rows.total) + " of " + rows.total}
              <button type="button" className="fw-iconbtn fw-iconbtn-sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))} aria-label="Previous page"><ChevronLeft size={14} /></button>
              <button type="button" className="fw-iconbtn fw-iconbtn-sm" disabled={offset + limit >= rows.total} onClick={() => setOffset(offset + limit)} aria-label="Next page"><ChevronRight size={14} /></button>
            </span>
          )}
        </form>
        <div className="fw-db-grid">
          {!rows && <div className="fw-empty-small">Loading…</div>}
          {rows && rows.error && <div className="fw-empty-small">{rows.error}</div>}
          {rows && rows.columns && (
            <table>
              <thead><tr>{rows.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
              <tbody>
                {rows.rows.map((row, i) => (
                  <tr key={i}>{row.map((value, j) => <td key={j} dir="auto" className={value === null ? "is-null" : ""}>{value === null ? "NULL" : String(value)}</td>)}</tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  )
}
