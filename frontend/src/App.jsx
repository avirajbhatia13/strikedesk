import { useState } from "react";
import Caliper from "./pages/Caliper.jsx";
import StrikeSelector from "./pages/StrikeSelector.jsx";
import Backtester from "./pages/Backtester.jsx";
import DataStatus from "./pages/DataStatus.jsx";

const PAGES = [
  { id: "caliper", label: "Caliper", component: Caliper },
  { id: "strikes", label: "Strike Selector", component: StrikeSelector },
  { id: "backtest", label: "Backtester", component: Backtester },
  { id: "data", label: "Data Pipeline", component: DataStatus },
];

export default function App() {
  const [pageId, setPageId] = useState("caliper");
  const Page = PAGES.find((p) => p.id === pageId).component;

  return (
    <div className="layout">
      <nav className="sidebar">
        <div className="brand">
          Strike<span>Desk</span>
        </div>
        {PAGES.map((p) => (
          <button
            key={p.id}
            className={`nav-item ${p.id === pageId ? "active" : ""}`}
            onClick={() => setPageId(p.id)}
          >
            {p.label}
          </button>
        ))}
      </nav>
      <main className="content">
        <Page />
      </main>
    </div>
  );
}
