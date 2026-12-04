"""Clean an Exness tick zip and save Parquet files + M1 candles + a job log.

Usage (run from the project folder):
    .venv\\Scripts\\python backend\\data_ingestion\\ingest_ticks.py data\\raw\\YOUR_FILE.zip

Rules (see documentation\\DECISIONS.md):
  * The raw zip is NEVER modified.
  * Invalid rows are rejected; exact duplicate rows are removed; everything else is kept.
  * Gaps (weekends, breaks) are NOT filled. M1 candles exist only for minutes that had ticks.
  * Importing the same file twice is refused unless you add --force.
"""
import argparse
import hashlib
import json
import sys
import traceback
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]          # the project folder
LOG_FILE = ROOT / "logs" / "ingestion_log.jsonl"
SOURCE = "exness_tick_history_zip"
ORIGIN = "historical_archive"


def now_utc():
    return datetime.now(timezone.utc)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def already_imported(digest):
    if not LOG_FILE.exists():
        return False
    for line in LOG_FILE.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if rec.get("status") == "SUCCESS" and rec.get("file_sha256") == digest:
            return True
    return False


def write_log(record):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, default=str) + "\n")


def save_parquet(df, final_path):
    """Write to a temp file first so a crash never leaves a half-written file."""
    final_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = final_path.with_suffix(".tmp")
    df.to_parquet(tmp, engine="pyarrow", compression="zstd", index=False)
    tmp.replace(final_path)


def run(zip_path, force):
    started = now_utc()
    job = {"job_id": str(uuid.uuid4()), "source": SOURCE, "data_origin": ORIGIN,
           "instrument": None, "data_type": "ticks", "file": zip_path.name,
           "start_time": started.isoformat(), "status": "RUNNING"}
    digest = sha256_of(zip_path)
    job["file_sha256"] = digest
    if already_imported(digest) and not force:
        print("This exact file was already imported successfully. Nothing to do.")
        print("(Add --force only if you really want to import it again.)")
        return 0
    try:
        with zipfile.ZipFile(zip_path) as z:
            member = [i for i in z.infolist() if not i.is_dir()][0]
            with z.open(member) as f:
                raw = pd.read_csv(f, usecols=["Symbol", "Timestamp", "Bid", "Ask"],
                                  dtype={"Symbol": "category"})
        received = len(raw)
        print(f"Read {received:,} rows from {member.filename}")

        ts = pd.to_datetime(raw["Timestamp"], format="%Y-%m-%d %H:%M:%S.%fZ",
                            utc=True, errors="coerce")
        df = pd.DataFrame({"time_utc": ts, "bid": raw["Bid"], "ask": raw["Ask"],
                           "symbol": raw["Symbol"].astype(str)})
        del raw

        # --- reject invalid rows (counted by reason) ---
        reasons = {}
        bad_time = df["time_utc"].isna()
        bad_px = df["bid"].isna() | df["ask"].isna() | (df["bid"] <= 0) | (df["ask"] <= 0)
        crossed = (~bad_px) & (df["ask"] < df["bid"])
        reasons["unreadable_timestamp"] = int(bad_time.sum())
        reasons["missing_or_nonpositive_price"] = int((bad_px & ~bad_time).sum())
        reasons["ask_below_bid"] = int((crossed & ~bad_time).sum())
        df = df[~(bad_time | bad_px | crossed)]
        rejected = received - len(df)

        # --- remove exact duplicate rows (keep first copy) ---
        before = len(df)
        df = df.drop_duplicates(subset=["time_utc", "bid", "ask"], keep="first")
        dupes_removed = before - len(df)

        # --- order check (sort only if needed, and say so) ---
        was_sorted = bool(df["time_utc"].is_monotonic_increasing)
        if not was_sorted:
            df = df.sort_values("time_utc", kind="stable")
        df = df.reset_index(drop=True)
        accepted = len(df)

        symbols = sorted(df["symbol"].unique())
        job["instrument"] = ",".join(symbols)
        first_t, last_t = df["time_utc"].iloc[0], df["time_utc"].iloc[-1]

        # --- provenance columns ---
        ingested_at = now_utc()
        df["source"] = SOURCE
        df["data_origin"] = ORIGIN
        df["source_file"] = zip_path.name
        df["file_sha256_12"] = digest[:12]
        df["ingested_at_utc"] = pd.Timestamp(ingested_at)
        for c in ["symbol", "source", "data_origin", "source_file", "file_sha256_12"]:
            df[c] = df[c].astype("category")

        stem = zip_path.stem
        ticks_path = ROOT / "data" / "processed" / "ticks" / "xauusd" / f"ticks_{stem}.parquet"
        save_parquet(df, ticks_path)

        # --- M1 candles from BID price; only minutes that had ticks ---
        g = df.set_index("time_utc")
        spread = (g["ask"] - g["bid"])
        m1 = g["bid"].resample("1min").ohlc()
        m1["tick_count"] = g["bid"].resample("1min").count()
        m1["spread_mean"] = spread.resample("1min").mean()
        m1["spread_max"] = spread.resample("1min").max()
        m1 = m1[m1["tick_count"] > 0].reset_index()
        m1.insert(0, "symbol", ",".join(symbols))
        m1["price_basis"] = "bid"
        m1["source"] = SOURCE
        m1["data_origin"] = ORIGIN
        m1["ingested_at_utc"] = pd.Timestamp(ingested_at)
        m1_path = ROOT / "data" / "processed" / "xauusd" / "m1" / f"m1_{stem}.parquet"
        save_parquet(m1, m1_path)

        job.update({
            "date_range_start": first_t.isoformat(), "date_range_end": last_t.isoformat(),
            "records_received": received, "records_accepted": accepted,
            "records_rejected": rejected, "rejected_by_reason": reasons,
            "exact_duplicates_removed": dupes_removed,
            "input_was_sorted": was_sorted, "m1_bars": len(m1),
            "ticks_file": str(ticks_path.relative_to(ROOT)),
            "m1_file": str(m1_path.relative_to(ROOT)),
            "completion_time": now_utc().isoformat(), "status": "SUCCESS", "error": None})
        write_log(job)

        mb = lambda p: p.stat().st_size / 1e6
        print("\nSUCCESS")
        print(f"  Received: {received:,}   Accepted: {accepted:,}   "
              f"Rejected: {rejected:,}   Exact duplicates removed: {dupes_removed:,}")
        print(f"  Rejected by reason: {reasons}")
        print(f"  Input already in time order: {was_sorted}")
        print(f"  Range: {first_t}  ->  {last_t}")
        print(f"  Ticks file : {ticks_path.relative_to(ROOT)}  ({mb(ticks_path):,.1f} MB)")
        print(f"  M1 file    : {m1_path.relative_to(ROOT)}  ({len(m1):,} bars, {mb(m1_path):,.1f} MB)")
        print(f"  Job log    : {LOG_FILE.relative_to(ROOT)}")
        return 0
    except Exception as exc:  # log the failure, then show it
        job.update({"completion_time": now_utc().isoformat(), "status": "FAILED",
                    "error": f"{type(exc).__name__}: {exc}"})
        write_log(job)
        print("\nFAILED:", job["error"])
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("zip_path", type=Path)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    sys.exit(run(a.zip_path, a.force))
