import { useEffect, useState } from "react";
import { apiGet } from "../api.js";

const fmt = (n, digits = 2) =>
  n == null ? "—" : n.toLocaleString("en-IN", { maximumFractionDigits: digits });

export default function StrikeSelector() {
  const [underlyings, setUnderlyings] = useState([]);
  const [selected, setSelected] = useState("");
  const [chain, setChain] = useState(null);
  const [strikes, setStrikes] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    apiGet("/underlyings")
      .then((list) => {
        setUnderlyings(list);
        if (list.length > 0) setSelected(list[0].underlying);
      })
      .catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!selected) return;
    setError(null);
    setChain(null);
    setStrikes(null);
    Promise.all([apiGet(`/chain/${selected}`), apiGet(`/strikes/${selected}`)])
      .then(([chainData, strikesData]) => {
        setChain(chainData);
        setStrikes(strikesData);
      })
      .catch((e) => setError(e.message));
  }, [selected]);

  return (
    <>
      <h1>Strike Selector</h1>
      <p className="subtitle">
        OTM puts for the current monthly expiry — premium, margin, and yield.
      </p>

      <div className="form-row" style={{ marginBottom: 20 }}>
        <label>
          Underlying
          <select value={selected} onChange={(e) => setSelected(e.target.value)}>
            {underlyings.map((u) => (
              <option key={u.underlying} value={u.underlying}>
                {u.underlying} (lot {u.lot_size})
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && <div className="error">{error}</div>}

      {chain && (
        <div className="cards">
          <div className="card">
            <div className="label">Spot</div>
            <div className="value">₹{fmt(chain.spot)}</div>
          </div>
          <div className="card">
            <div className="label">Expiry</div>
            <div className="value">
              {chain.expiry} {strikes ? `(${strikes.dte}d)` : ""}
            </div>
          </div>
          <div className="card">
            <div className="label">ATM IV</div>
            <div className="value">
              {chain.atm_iv != null ? `${(chain.atm_iv * 100).toFixed(1)}%` : "—"}
            </div>
          </div>
          <div className="card">
            <div className="label">IV Percentile</div>
            <div className="value">
              {chain.iv_percentile != null ? `${chain.iv_percentile}` : "—"}
            </div>
            <div className="label">of {chain.history_snapshots} snapshots</div>
          </div>
        </div>
      )}

      {strikes && (
        <div className="panel">
          <table>
            <thead>
              <tr>
                <th>Strike</th>
                <th>Premium</th>
                <th>Dist %</th>
                <th>IV</th>
                <th>OI</th>
                <th>Premium/lot</th>
                <th>Margin ~</th>
                <th>RoM %</th>
                <th>Annualized %</th>
              </tr>
            </thead>
            <tbody>
              {strikes.strikes.map((s) => (
                <tr key={s.strike}>
                  <td>{fmt(s.strike, 0)}</td>
                  <td>{fmt(s.premium)}</td>
                  <td>{fmt(s.distance_pct)}</td>
                  <td>{s.iv != null ? `${(s.iv * 100).toFixed(1)}%` : "—"}</td>
                  <td>{fmt(s.oi, 0)}</td>
                  <td>₹{fmt(s.premium_per_lot, 0)}</td>
                  <td>₹{fmt(s.margin_approx, 0)}</td>
                  <td>{fmt(s.return_on_margin_pct)}</td>
                  <td>{fmt(s.annualized_pct, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="note">{strikes.margin_note}</p>
        </div>
      )}
    </>
  );
}
