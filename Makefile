# Daily workflow:
#   make token    -> refresh Kite access token (interactive, once per trading day)
#   make ingest   -> pull OHLC + option chain snapshot into Supabase

.PHONY: ingest ingest-ohlc ingest-chain token api

ingest: ingest-ohlc ingest-chain

ingest-ohlc:
	cd backend && python3 -m ingestion.ingest_ohlc

ingest-chain:
	cd backend && python3 -m ingestion.ingest_chain

token:
	cd backend && python3 -m ingestion.generate_token

api:
	cd backend && uvicorn app.main:app --reload --port 8000
