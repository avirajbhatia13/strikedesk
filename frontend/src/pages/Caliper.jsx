import { useRef, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const fmt = (n, digits = 2) =>
  n == null ? "—" : n.toLocaleString("en-IN", { maximumFractionDigits: digits });

export default function Caliper() {
  const fileRef = useRef(null);
  const [fileName, setFileName] = useState(null);
  const [params, setParams] = useState({
    entry_weekday: 1, expiry_weekday: 1, entry_time: "09:15", coverage_pct: 90,
  });
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const set = (key) => (e) => setParams({ ...params, [key]: e.target.value });

  const run = async () => {
    const file = fileRef.current?.files?.[0];
    if (!file) return;
    setBusy(true);
    setError(null);
    const body = new FormData();
    body.append("file", file);
    Object.entries(params).forEach(([k, v]) => body.append(k, v));
    try {
      const res = await fetch(`${API}/caliper/analyze`, { method: "POST", body });
      if (!res.ok) throw new Error((await res.json()).detail ?? res.statusText);
      setResult(await res.json());
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  // Scatter data: cycle close returns over time, split by outlier status.
  const scatter = result
    ? result.cycles.records.map((c) => ({
        t: new Date(c.entry_date).getTime(),
        ret: c.close_ret_pct,
        out:
          c.close_ret_pct < result.outliers.lower_bound_pct ? "down"
          : c.close_ret_pct > result.outliers.upper_bound_pct ? "up"
          : null,
      }))
    : [];

  return (
    <>
      <h1>Caliper</h1>
      <p className="subtitle">
        Upload 1-minute OHLC data for any stock — get the movement statistics
        you'd otherwise only have from years of watching it.
      </p>

      <div className="panel">
        <div className="form-row">
          <label>
            1-min OHLC file (CSV / Excel)
            <input type="file" ref={fileRef} accept=".csv,.xlsx,.xls"
                   onChange={(e) => setFileName(e.target.files?.[0]?.name ?? null)} />
          </label>
          <label>
            Entry day
            <select value={params.entry_weekday} onChange={set("entry_weekday")}>
              {WEEKDAYS.map((d, i) => <option key={d} value={i}>{d}</option>)}
            </select>
          </label>
          <label>
            Entry time
            <input value={params.entry_time} onChange={set("entry_time")}
                   style={{ width: 70 }} />
          </label>
          <label>
            Expiry day
            <select value={params.expiry_weekday} onChange={set("expiry_weekday")}>
              {WEEKDAYS.map((d, i) => <option key={d} value={i}>{d}</option>)}
            </select>
          </label>
          <label>
            Boundary coverage %
            <input type="number" min="50" max="99" value={params.coverage_pct}
                   onChange={set("coverage_pct")} style={{ width: 70 }} />
          </label>
          <button className="primary" onClick={run} disabled={busy || !fileName}>
            {busy ? "Analyzing…" : "Analyze"}
          </button>
        </div>
        <p className="note">
          Expected columns: datetime (or date + time), open, high, low, close,
          volume. Cycle: entry day/time → next expiry-day close. A side counts
          as busted if the intraday extreme touches the distance, not just the close.
        </p>
      </div>

      {error && <div className="error">{error}</div>}

      {result && (
        <>
          <div className="cards">
            <div className="card">
              <div className="label">Data span</div>
              <div className="value">{result.daily.trading_days}d</div>
              <div className="label">{fmt(result.meta.rows, 0)} bars</div>
            </div>
            <div className="card">
              <div className="label">Avg daily range</div>
              <div className="value">{fmt(result.daily.mean_range_pct)}%</div>
              <div className="label">p95 {fmt(result.daily.p95_range_pct)}%</div>
            </div>
            <div className="card">
              <div className="label">Annualized vol</div>
              <div className="value">{fmt(result.daily.annualized_vol_pct, 1)}%</div>
              <div className="label">σ daily {fmt(result.daily.std_daily_ret_pct)}%</div>
            </div>
            <div className="card">
              <div className="label">Cycles</div>
              <div className="value">{result.cycles.n}</div>
              <div className="label">avg {result.cycles.mean_days} days</div>
            </div>
            <div className="card">
              <div className="label">Avg monthly move</div>
              <div className="value">{fmt(result.monthly.mean_abs_monthly_move_pct)}%</div>
              <div className="label">{fmt(result.monthly.pct_positive_months, 0)}% months up</div>
            </div>
          </div>

          <div className="panel">
            <h3 style={{ marginTop: 0 }}>Win probability by strike distance</h3>
            <table>
              <thead>
                <tr>
                  <th>Distance</th>
                  <th>Short call survives</th>
                  <th>Short put survives</th>
                  <th>Strangle survives</th>
                  <th>Call busts</th>
                  <th>Put busts</th>
                </tr>
              </thead>
              <tbody>
                {result.win_table.map((r) => (
                  <tr key={r.distance_pct}>
                    <td>{r.distance_pct}%</td>
                    <td className={r.call_side_win_pct >= 90 ? "pos" : ""}>
                      {r.call_side_win_pct}%
                    </td>
                    <td className={r.put_side_win_pct >= 90 ? "pos" : ""}>
                      {r.put_side_win_pct}%
                    </td>
                    <td>{r.strangle_win_pct}%</td>
                    <td className={r.call_busts > 0 ? "neg" : ""}>{r.call_busts}</td>
                    <td className={r.put_busts > 0 ? "neg" : ""}>{r.put_busts}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="note">
              Bust = intraday touch of the distance at any point during the
              cycle, over {result.cycles.n} historical cycles.
            </p>
          </div>

          <div className="panel">
            <h3 style={{ marginTop: 0 }}>
              Cycle returns — {result.outliers.coverage_pct}% boundaries at{" "}
              {result.outliers.lower_bound_pct}% / {result.outliers.upper_bound_pct}%
              &nbsp;·&nbsp; {result.outliers.n_outliers} outliers
              ({result.outliers.outlier_rate_pct}%): {result.outliers.downside} down,{" "}
              {result.outliers.upside} up
            </h3>
            <div style={{ height: 280 }}>
              <ResponsiveContainer>
                <ScatterChart margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
                  <CartesianGrid stroke="#2a3342" strokeDasharray="3 3" />
                  <XAxis dataKey="t" type="number" domain={["dataMin", "dataMax"]}
                         stroke="#8b94a5"
                         tickFormatter={(t) => new Date(t).getFullYear()} />
                  <YAxis dataKey="ret" stroke="#8b94a5"
                         tickFormatter={(v) => `${v}%`} />
                  <Tooltip
                    contentStyle={{ background: "#1d2430", border: "1px solid #2a3342" }}
                    formatter={(v) => [`${v}%`, "Cycle return"]}
                    labelFormatter={(t) => new Date(t).toISOString().slice(0, 10)}
                  />
                  <ReferenceLine y={result.outliers.upper_bound_pct}
                                 stroke="#8b94a5" strokeDasharray="6 4" />
                  <ReferenceLine y={result.outliers.lower_bound_pct}
                                 stroke="#8b94a5" strokeDasharray="6 4" />
                  <Scatter data={scatter}>
                    {scatter.map((p, i) => (
                      <Cell key={i}
                            fill={p.out === "down" ? "#ef6a6a"
                                  : p.out === "up" ? "#3fca8b" : "#66708a"} />
                    ))}
                  </Scatter>
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          </div>

          {result.outliers.outliers.length > 0 && (
            <div className="panel">
              <h3 style={{ marginTop: 0 }}>Outlier cycles</h3>
              <table>
                <thead>
                  <tr><th>Entry</th><th>Expiry</th><th>Return</th><th>Side</th></tr>
                </thead>
                <tbody>
                  {result.outliers.outliers.map((o, i) => (
                    <tr key={i}>
                      <td>{o.entry_date}</td>
                      <td>{o.expiry_date}</td>
                      <td className={o.side === "downside" ? "neg" : "pos"}>
                        {o.close_ret_pct}%
                      </td>
                      <td>{o.side}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="panel">
            <h3 style={{ marginTop: 0 }}>Month-by-month move (first → last close)</h3>
            <table>
              <thead>
                <tr>
                  <th>Year</th>
                  {MONTHS.map((m) => <th key={m}>{m}</th>)}
                </tr>
              </thead>
              <tbody>
                {result.monthly.grid.map((row) => (
                  <tr key={row.year}>
                    <td>{row.year}</td>
                    {MONTHS.map((_, i) => {
                      const v = row.months[String(i + 1)] ?? row.months[i + 1];
                      return (
                        <td key={i} className={v > 0 ? "pos" : v < 0 ? "neg" : ""}>
                          {v != null ? `${v}` : "—"}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="panel">
            <h3 style={{ marginTop: 0 }}>Average volume by hour</h3>
            <div style={{ height: 220 }}>
              <ResponsiveContainer>
                <BarChart data={result.volume_by_hour}>
                  <CartesianGrid stroke="#2a3342" strokeDasharray="3 3" />
                  <XAxis dataKey="hour" stroke="#8b94a5" />
                  <YAxis stroke="#8b94a5"
                         tickFormatter={(v) => `${(v / 1000).toFixed(0)}k`} />
                  <Tooltip
                    contentStyle={{ background: "#1d2430", border: "1px solid #2a3342" }}
                    formatter={(v) => [fmt(v, 0), "Avg volume"]}
                  />
                  <Bar dataKey="avg_volume" fill="#5b9cf5" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </>
      )}
    </>
  );
}
