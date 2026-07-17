import { useEffect, useState } from "react";
import { apiGet } from "../api.js";

export default function DataStatus() {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    apiGet("/status").then(setStatus).catch((e) => setError(e.message));
  }, []);

  return (
    <>
      <h1>Data Pipeline</h1>
      <p className="subtitle">
        What the ingestion jobs have loaded. Run <code>make ingest</code> daily
        while the market is open.
      </p>

      {error && <div className="error">{error}</div>}

      {status && (
        <>
          <div className="panel">
            <table>
              <thead>
                <tr><th>Symbol</th><th>Daily candles</th><th>Last date</th></tr>
              </thead>
              <tbody>
                {status.ohlc.map((row) => (
                  <tr key={row.symbol}>
                    <td>{row.symbol}</td>
                    <td>{row.candles}</td>
                    <td>{row.last_date ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <table>
              <thead>
                <tr><th>Underlying</th><th>Chain snapshots</th><th>Last snapshot</th></tr>
              </thead>
              <tbody>
                {status.chain_snapshots.length === 0 && (
                  <tr><td colSpan={3}>No snapshots yet.</td></tr>
                )}
                {status.chain_snapshots.map((row) => (
                  <tr key={row.underlying}>
                    <td>{row.underlying}</td>
                    <td>{row.snapshots}</td>
                    <td>{row.last_snapshot}</td>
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
