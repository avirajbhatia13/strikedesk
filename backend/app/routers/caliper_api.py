"""Caliper endpoint: upload 1-minute OHLC (CSV/Excel), get the full metrics
bundle. Stateless by design — the file is analyzed in memory and nothing is
stored; re-upload is cheap and the DB stays reserved for market-pipeline data.
"""

from fastapi import APIRouter, Form, HTTPException, UploadFile

from caliper.analysis import analyze, load_ohlc

router = APIRouter(prefix="/caliper")

MAX_UPLOAD_BYTES = 200 * 1024 * 1024  # ~6 years of 1-min bars is well under this


@router.post("/analyze")
async def analyze_upload(
    file: UploadFile,
    entry_weekday: int = Form(default=1, ge=0, le=4),    # 0=Mon .. 4=Fri
    expiry_weekday: int = Form(default=1, ge=0, le=4),
    entry_time: str = Form(default="09:15"),
    coverage_pct: float = Form(default=90.0, ge=50.0, le=99.0),
) -> dict:
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large.")
    try:
        df = load_ohlc(raw, file.filename or "upload.csv")
        return analyze(df, entry_weekday, expiry_weekday, entry_time, coverage_pct)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
