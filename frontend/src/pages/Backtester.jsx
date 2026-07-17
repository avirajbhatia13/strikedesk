import { useEffect, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiGet, apiPost } from "../api.js";

const fmt = (n, digits = 2) =>
  n == null ? "—" : n.toLocaleString("en-IN", { maximumFractionDigits: digits });

const DEFAULTS = {
  underlying: "HDFCBANK",
  otm_distance_pct: 5,
  entry_dte: 35,
  profit_exit_pct: 50,
  start_date: "2018-01-01",
  end_date: new Date().toISOString().slice(0, 10),
};

export default function Backtester() {
  const [form, setForm] = useState(DEFAULTS);
  const [underlyings, setUnderlyings] = useState([]);
  const [result, setResult] = useState(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    apiGet("/underlyings")
      .then(setUnderlyings)
      .catch(() => setUnderlyings([]));
  }, []);

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const run = () => {
    setRunning(true);
    setError(null);
    apiPost("/backtest/run", {
      ...form,
      otm_distance_pct: Number(form.otm_distance_pct),
      entry_dte: Number(form.entry_dte),
      profit_exit_pct: Number(form.profit_exit_pct),
    })
      .then(setResult)
      .catch((e) => setError(e.message))
      .finally(() => setRunning(false));
  };

  return (
    <>
      <h1>Backtester</h1>
      <p className="subtitle">
        Short put, modeled with Black–Scholes on historical volatility — one
        strategy template, parameterized.
      </p>

      <div className="panel">
        <div className="form-row">
          <label>
            Underlying
            {underlyings.length > 0 ? (
              <select value={form.underlying} onChange={set("underlying")}>
                {underlyings.map((u) => (
                  <option key={u.underlying}>{u.underlying}</option>
                ))}
              </select>
            ) : (
              <input value={form.underlying} onChange={set("underlying")} />
            )}
          </label>
          <label>
            OTM distance %
            <input type="number" step="0.5" value={form.otm_distance_pct}
                   onChange={set("otm_distance_pct")} style={{ width: 90 }} />
          </label>
          <label>
            Entry DTE ≤
            <input type="number" value={form.entry_dte}
                   onChange={set("entry_dte")} style={{ width: 70 }} />
          </label>
          <label>
            Profit exit %
            <input type="number" value={form.profit_exit_pct}
                   onChange={set("profit_exit_pct")} style={{ width: 70 }} />
          </label>
          <label>
            From
            <input type="date" value={form.start_date} onChange={set("start_date")} />
          </label>
          <label>
            To
            <input type="date" value={form.end_date} onChange={set("end_date")} />
          </label>
          <button className="primary" onClick={run} disabled={running}>
            {running ? "Running…" : "Run backtest"}
          </button>
        </div>
      </div>

      {error && <div className="error">{error}</div>}

      {result && (
        <>
          <div className="cards">
            <div className="card">
              <div className="label">Total return</div>
              <div className={`value ${result.total_return_pct >= 0 ? "pos" : "neg"}`}>
                {fmt(result.total_return_pct)}%
              </div>
            </div>
            <div className="card">
              <div className="label">Max drawdown</div>
              <div className="value neg">{fmt(result.max_drawdown_pct)}%</div>
            </div>
            <div className="card">
              <div className="label">Win rate</div>
              <div className="value">{fmt(result.win_rate_pct, 1)}%</div>
            </div>
            <div className="card">
              <div className="label">Trades</div>
              <div className="value">{result.n_trades}</div>
            </div>
            <div className="card">
              <div className="label">Capital (first margin)</div>
              <div className="value">₹{fmt(result.capital, 0)}</div>
            </div>
          </div>

          <div className="panel" style={{ height: 300 }}>
            <ResponsiveContainer>
              <LineChart data={result.equity_curve}>
                <CartesianGrid stroke="#2a3342" strokeDasharray="3 3" />
                <XAxis dataKey="date" stroke="#8b94a5" minTickGap={60} />
                <YAxis stroke="#8b94a5" domain={["auto", "auto"]}
                       tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} />
                <Tooltip
                  contentStyle={{ background: "#1d2430", border: "1px solid #2a3342" }}
                  formatter={(v) => [`₹${fmt(v, 0)}`, "Equity"]}
                />
                <Line type="monotone" dataKey="equity" stroke="#5b9cf5"
                      dot={false} strokeWidth={1.6} />
              </LineChart>
            </ResponsiveContainer>
          </div>

          <div className="panel">
            <table>
              <thead>
                <tr>
                  <th>Entry</th>
                  <th>Exit</th>
                  <th>Expiry</th>
                  <th>Strike</th>
                  <th>Entry prem</th>
                  <th>Exit prem</th>
                  <th>P&L</th>
                  <th>Reason</th>
                </tr>
              </thead>
              <tbody>
                {result.trades.map((t, i) => (
                  <tr key={i}>
                    <td>{t.entry_date}</td>
                    <td>{t.exit_date}</td>
                    <td>{t.expiry}</td>
                    <td>{fmt(t.strike, 0)}</td>
                    <td>{fmt(t.entry_premium)}</td>
                    <td>{fmt(t.exit_premium)}</td>
                    <td className={t.pnl >= 0 ? "pos" : "neg"}>₹{fmt(t.pnl, 0)}</td>
                    <td>{t.exit_reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
