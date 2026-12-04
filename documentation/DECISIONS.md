# Decisions Log

## Agreed starting configuration
- Instrument: XAUUSD (Exness symbol in our sample: XAUUSDm)
- Data source: Exness tick-history zip downloads (availability checked month by month)
- Cloud: Google Cloud (GCS for raw, BigQuery for analytics)
- Language: Python 3.12 backend (virtual environment `.venv`), MQL5 Expert Advisor, MetaTrader 5
- Source control: GitHub (private repo; no data, no secrets)
- Mode: research and demo only. Live trading requires explicit written approval.

## Architecture review - critical issues flagged
1. **Cloud Run cannot run MT5.** Always-on execution needs a Windows VPS or broker-hosted option. Costs money; quote before deciding.
2. **BigQuery Sandbox is temporary** (10 GiB lifetime storage, 60-day table expiry, no streaming/DML). Prototype only; permanent raw archive elsewhere.
3. **Archive data differs from your live MT5 feed.** Track provenance on every record.
4. **No accuracy or profit guarantees.** Success = validated, risk-adjusted, cost-aware results.
5. **Free tier will not cover everything** (5 years of ticks, 24/7 compute).

## Data handling rules (agreed 2026-12-05)
- Raw zip files are never modified.
- Cleaned layer: reject invalid rows (unreadable time, missing/non-positive price, ask below bid); remove EXACT duplicate rows (same time, bid, ask); KEEP repeated timestamps with different prices.
- Gaps (weekends, daily break ~21:58-23:00 UTC, holidays) are NOT filled.
- Large price jumps are flagged, not deleted (weekend-reopen gaps and 13:30 UTC news moves are real behaviour).
- M1 candles: built from BID price, only for minutes that had ticks; tick_count and spread stats stored per bar.
- Every record carries: source, data_origin (historical_archive), source file, file hash, ingestion time.
- Importing the same file twice is refused unless forced. Every job is logged in logs/ingestion_log.jsonl.

## Findings from the Nov 2026 sample (measured)
- 8,400,900 ticks/month; 79 MB zipped, 536 MB CSV, 72.9 MB cleaned Parquet; 28,711 M1 bars (0.9 MB).
- Timestamps end in Z; weekend and daily-break pattern strongly consistent with UTC (to be confirmed against MT5).
- 5-year estimate (extrapolated): ticks ~4.4 GB Parquet, M1 ~55 MB.

## Build order
Foundation -> historical data (small sample first) -> validation -> live data -> features -> models -> risk/decision -> API/dashboard -> EA -> demo -> live readiness.
