"""FastAPI app. Serves the strike selector and backtester APIs (Phases 2-3).

The ingestion pipeline (backend/ingestion/) deliberately does NOT run through
this app — it's a batch layer that must work even when the API is down.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import backtest_api, caliper_api, market

app = FastAPI(title="StrikeDesk API")
app.include_router(market.router)
app.include_router(backtest_api.router)
app.include_router(caliper_api.router)

# Frontend dev server (Vite) runs on a different port; production origin
# added in Phase 4.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
