# Project Checklist

_Last updated: 2026-12-05 (end of Session 2)_

## Completed (confirmed by you)
- [x] Architecture reviewed (see DECISIONS.md)
- [x] Project folder scaffold on your PC; GitHub private repo `xauusd-ai-platform` (scaffold committed)
- [x] Google Cloud project `xauusd-ai-platform` (BigQuery Sandbox, no billing) + dataset `xauusd_research` (us-central1)
- [x] Python 3.12.10 installed; project virtual environment `.venv` created (Python 3.12.10)
- [x] VS Code installed; pandas 3.1.2 + pyarrow 26.0.1 installed
- [x] Exness sample downloaded: `Exness_XAUUSDm_2026_11.zip` (symbol XAUUSDm, Nov 2026)
- [x] Sample inspected (`inspect_sample.py`) and quality-checked (`validate_ticks.py`)
- [x] Ingestion pipeline built and run (`ingest_ticks.py`): 8,400,900 received, 8,398,229 accepted, 0 rejected, 2,671 exact duplicates removed
- [x] M1 candles (28,711 bars) loaded to BigQuery table `xauusd_research.m1_xauusd`; counts verified against the job log

## In progress
- [ ] Save new scripts + requirements.txt + this checklist to GitHub (web upload; no data files)

## Not started
- [ ] Phase 2 remainder: decide how many months of history we can actually download from Exness (find the oldest available month); plan the full import
- [ ] Phase 2: confirm timezone is UTC by comparing against MT5 chart (evidence so far: strongly consistent with UTC)
- [ ] Phase 2: BigQuery tables for logs (ingestion_log) and partitioned design for the full M1 history
- [ ] Phase 3: live data
- [ ] Phases 4-10 (see master prompt)

## Errors / unresolved problems
- Python 3.14 is also installed; TensorFlow officially supports 3.10-3.13 only (per sources checked Nov 2026). Always use `.venv` (3.12).
- Archive spread looks unusually stable (median 0.240, 99th pct 0.240, max 0.680 in Nov 2026). Do NOT use it for cost modelling until compared with the live MT5 feed.
- Unexplained: tick activity peaks at 01:00 UTC. Investigate in Phase 4.
- `XAUUSDm` is a micro-account variant; how it differs from a standard-account symbol is not verified.

## Decisions needing my approval
- Enabling a Google Cloud billing account (needed for Cloud Storage free tier; Google docs: $300 trial credit / 90 days). Not needed yet.
- Where to keep the full tick history (local Parquet vs cloud) - estimated ~4.4 GB for 5 years of ticks, M1 only ~55 MB.
- Windows VPS for always-on MT5 (cost quote needed) - Phase 8/9.

## Estimated future costs
- Phases 1-2: 0 so far (sandbox + local files).
- Ticks for 5 years: ~4.4 GB Parquet (estimate from one month, will vary).
- Always-on MT5 (Windows VPS): paid, to be quoted before any decision.

## Security concerns
- Never share MT5 password, API keys, or private keys in chat or GitHub.
- Data files and `.venv` are excluded from GitHub via `.gitignore`.

## Testing / validation status
- Data: November 2026 sample validated (no unreadable values, no out-of-order ticks, no negative spreads; gaps match weekends/daily break; 10 jumps >5 USD flagged, kept).
- Scripts tested on small synthetic files with planted errors, then run on the real file.
- Nothing trained, nothing backtested. No trading results exist.
