"""Read-only quality check for an Exness tick zip. Never modifies the raw file.
Usage (from the project folder):
    .venv\\Scripts\\python backend\\data_validation\\validate_ticks.py data\\raw\\YOUR_FILE.zip
Findings are FLAGS for a human to review. Nothing is deleted or fixed here.
"""
import sys
import zipfile

import numpy as np
import pandas as pd

BIG_GAP_SECONDS = 60       # report gaps longer than this
JUMP_USD = 5.0             # flag mid-price moves larger than this between ticks


def load(path):
    with zipfile.ZipFile(path) as z:
        members = [i for i in z.infolist() if not i.is_dir()]
        name = members[0].filename
        with z.open(name) as f:
            df = pd.read_csv(f, usecols=["Symbol", "Timestamp", "Bid", "Ask"],
                             dtype={"Symbol": "category"})
    return name, df


def main(path):
    name, df = load(path)
    print(f"FILE: {name}")
    print(f"ROWS: {len(df):,}")
    print(f"SYMBOLS: {list(df['Symbol'].cat.categories)}")

    # --- timestamps ---
    ts = pd.to_datetime(df["Timestamp"], format="%Y-%m-%d %H:%M:%S.%fZ",
                        utc=True, errors="coerce")
    bad_ts = int(ts.isna().sum())
    print(f"\n1. UNREADABLE TIMESTAMPS: {bad_ts:,}")
    print(f"   Missing bid/ask values: bid={int(df['Bid'].isna().sum()):,} "
          f"ask={int(df['Ask'].isna().sum()):,}")
    ok = ts.notna()
    df = df[ok].reset_index(drop=True)
    ts = ts[ok].reset_index(drop=True)
    print(f"   First tick: {ts.iloc[0]}   Last tick: {ts.iloc[-1]}")

    # --- duplicates ---
    dup_full = int(pd.DataFrame({"t": ts, "b": df["Bid"], "a": df["Ask"]}).duplicated().sum())
    dup_ts = int(ts.duplicated().sum())
    print(f"\n2. DUPLICATES: identical (time,bid,ask) rows = {dup_full:,}; "
          f"repeated timestamps = {dup_ts:,}")
    print("   (Repeated timestamps with different prices can be normal: two ticks in the same millisecond.)")

    # --- order ---
    # Convert explicitly to nanoseconds: newer pandas may store microseconds.
    t_ns = ts.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy().astype("datetime64[ns]").astype("int64")
    step = np.diff(t_ns) / 1e9
    backwards = int((step < 0).sum())
    print(f"\n3. OUT-OF-ORDER STEPS (time goes backwards): {backwards:,}")

    # --- prices ---
    bid = df["Bid"].to_numpy(dtype="float64")
    ask = df["Ask"].to_numpy(dtype="float64")
    nonpos = int(((bid <= 0) | (ask <= 0)).sum())
    spread = ask - bid
    print(f"\n4. PRICES: non-positive = {nonpos:,}")
    print(f"   Ask below bid (negative spread): {int((spread < 0).sum()):,}")
    print(f"   Zero spread: {int((spread == 0).sum()):,}")
    q = np.nanquantile(spread, [0, 0.5, 0.99, 1])
    print(f"   Spread  min={q[0]:.3f}  median={q[1]:.3f}  99th pct={q[2]:.3f}  max={q[3]:.3f}")

    # --- gaps ---
    gaps = pd.DataFrame({"gap_seconds": step, "from": ts.iloc[:-1].to_numpy(),
                         "to": ts.iloc[1:].to_numpy()})
    big = gaps[gaps["gap_seconds"] > BIG_GAP_SECONDS].sort_values(
        "gap_seconds", ascending=False)
    print(f"\n5. GAPS LONGER THAN {BIG_GAP_SECONDS}s: {len(big):,}  (weekend closure should be one of them)")
    for _, r in big.head(10).iterrows():
        print(f"   {r['gap_seconds']/3600:8.2f} h   {pd.Timestamp(r['from'])}  ->  {pd.Timestamp(r['to'])}")

    # --- jumps ---
    mid = (bid + ask) / 2
    jump = np.abs(np.diff(mid))
    n_jump = int((jump > JUMP_USD).sum())
    print(f"\n6. PRICE JUMPS bigger than {JUMP_USD} USD between consecutive ticks: {n_jump:,}")
    idx = np.argsort(jump)[::-1][:5]
    for i in idx:
        print(f"   {jump[i]:8.3f} USD   at {ts.iloc[i+1]}   ({mid[i]:.3f} -> {mid[i+1]:.3f})")

    # --- activity by hour (helps confirm the time zone) ---
    print("\n7. TICKS PER HOUR OF DAY (as labeled in the file):")
    by_hour = ts.dt.hour.value_counts().sort_index()
    top = by_hour.max()
    for h, c in by_hour.items():
        print(f"   {h:02d}:00  {c:>9,}  {'#' * int(30 * c / top)}")
    print("\nDONE. Nothing was changed.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Please give the path to the zip file.")
        sys.exit(1)
    main(sys.argv[1])
