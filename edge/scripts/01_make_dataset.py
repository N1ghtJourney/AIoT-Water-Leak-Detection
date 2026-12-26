"""
01_make_dataset.py  -  builds data/dataset.csv  and  data/dataset_card.md      (task 6.1)

Run from the kit root folder:      python scripts/01_make_dataset.py
Options:   --scenarios 160   --seed 42   --out data/dataset.csv   --vib-source auto|real|synthetic

Vibration source:
  auto       (default) use the REAL MPU6050 recordings if scripts/00_get_real_vibration.py has prepared them, else synthetic
  real       stop with an error if the real recordings are missing
  synthetic  never use the real recordings
The file data/dataset_card.md documents the source and the method (the teacher requires this).
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import leakgen  # noqa: E402

BANK_CSV = os.path.join("data", "public", "vib_windows.csv")


def load_bank_pools(min_windows=20):
    """Returns (train_bank, test_bank, description) built from the real vibration windows, or (None, None, reason).
    Train and test banks never share a recording (no leakage): whole pipe spans are held out when there are enough of them."""
    if not os.path.exists(BANK_CSV):
        return None, None, f"{BANK_CSV} not found"
    b = pd.read_csv(BANK_CSV, dtype={"group": str})
    if b["label"].nunique() < 2:
        return None, None, "the real data contains only one class"
    groups = {lab: sorted(b[b.label == lab]["group"].unique()) for lab in ("healthy", "leak")}
    common = sorted(set(groups["healthy"]) & set(groups["leak"]))
    if len(common) >= 2:
        held = common[-1]                                           # leave-one-span-out: the last span is the TEST span
        test_mask = b["group"] == held
        how = f"pipe span '{held}' (all its recordings, healthy and leaking) held out for the TEST scenarios"
    else:                                                          # fallback: hold out ~25 % of the recordings of each class
        rng = np.random.default_rng(1)
        test_mask = pd.Series(False, index=b.index)
        for lab in ("healthy", "leak"):
            recs = sorted(b[b.label == lab]["recording"].unique())
            k = max(1, len(recs) // 4)
            test_mask |= b["recording"].isin(rng.choice(recs, k, replace=False))
        how = "about 25 % of the recordings of each class held out for the TEST scenarios (too few pipe spans for a span-level hold-out)"
    def bank(mask):
        sub = b[mask]
        return dict(healthy=sub[sub.label == "healthy"]["vib_std_g"].to_numpy(), leak=sub[sub.label == "leak"]["vib_std_g"].to_numpy())
    tr, te = bank(~test_mask), bank(test_mask)
    assert set(b[~test_mask]["recording"]).isdisjoint(set(b[test_mask]["recording"])), "a recording is in both pools"
    for name, bk in (("train", tr), ("test", te)):
        if min(len(bk["healthy"]), len(bk["leak"])) < min_windows:
            return None, None, f"too few real windows for the {name} pool"
    return tr, te, how


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", type=int, default=160)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=os.path.join("data", "dataset.csv"))
    ap.add_argument("--vib-source", choices=["auto", "real", "synthetic"], default="auto")
    args = ap.parse_args()

    tr_bank = te_bank = None
    note = "synthetic vibration model (no real recordings used)"
    if args.vib_source != "synthetic":
        tr_bank, te_bank, how = load_bank_pools()
        if tr_bank is None:
            if args.vib_source == "real":
                sys.exit(f"vib-source=real but: {how}. Run scripts/00_get_real_vibration.py first.")
            print(f"NOTE: real vibration not used ({how}). Using the SYNTHETIC vibration model.\n"
                  f"      For the real MPU6050 data run:  python scripts/00_get_real_vibration.py --download\n")
        else:
            note = f"REAL MPU6050 vibration windows (Ariyo & Matthew 2026); {how}"

    rng = np.random.default_rng(args.seed)
    frames = []
    for sid in range(args.scenarios):
        split = "test" if sid % 4 == 3 else "train"                   # 25 % of the scenarios, decided BEFORE generating
        bank = (te_bank if split == "test" else tr_bank) if tr_bank is not None else None
        s = leakgen.make_scenario(rng, sid, bank=bank)
        d = pd.DataFrame({k: s[k] for k in ["scenario", "t", "p", "vib", "f", "label", "event"]})
        d.insert(1, "split", split)
        d["vib_source"] = s["vib_source"]
        frames.append(d)
    df = pd.concat(frames, ignore_index=True)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    df.to_csv(args.out, index=False)

    n_leak_scen = int(df.groupby("scenario")["label"].max().sum())
    print(f"Saved {args.out}")
    print(f"  rows: {len(df)}   scenarios: {args.scenarios}   (requirement: at least 1000 samples)")
    print(f"  vibration source: {note}")
    print(f"  split: train {int((df.split == 'train').sum())} rows, test {int((df.split == 'test').sum())} rows (decided by scenario)")
    print(f"  label 1 (leak): {int(df['label'].sum())} rows = {100 * df['label'].mean():.1f} %   scenarios containing a leak: {n_leak_scen} of {args.scenarios}")
    print("  event counts (rows):")
    print(df["event"].value_counts().head(8).to_string())
    print(df[["p", "vib", "f"]].describe().round(4).to_string())

    card = f"""# Dataset card - water-leak AIoT project (generated by scripts/01_make_dataset.py)

**File:** `{os.path.basename(args.out)}` - {len(df)} rows (1 row = 1 second of one pipe), {args.scenarios} scenarios of 60 s, seed {args.seed}.

**Columns:** `scenario` (pipe id), `split` (train/test, decided per scenario before generation), `t` (second), `p` (pressure, bar),
`vib` (vibration, g = standard deviation of the acceleration magnitude over 10 readings), `f` (flow, L/min),
`label` (1 = leak active), `event` (what happens: normal, leak, pump_start, valve_close, demand_peak, glitch, combinations),
`vib_source` (real / synthetic).

## Sources
- **Pressure and flow: simulated** with two hydraulic laws (friction loss `R*Q^1.852`, Hazen-Williams type; leak through an orifice
  `Q_leak = C*sqrt(p)`). All parameters are assumptions [E]. No public dataset contains pressure, vibration and flow together.
- **Vibration:** {note}.
- Real vibration data: T. O. Ariyo and A. Matthew, *Vibration-Based Pipeline Leak Detection Dataset Using Linear Discriminant Analysis (LDA)*,
  Mendeley Data, V1, 2026, doi:10.17632/575fy2tm7k.1, licence CC BY 4.0.

## False alarms included (label 0, they look like leaks)
pump start (pressure up, strong vibration), valve closing (surge, less flow), demand peak (more flow, lower pressure, no vibration),
sensor glitches (1 % of the seconds).

## Leakage protection and train / validation / test
Test = the scenarios with `split == test`, decided by scenario before generation. With real vibration, the train and the test scenarios use DIFFERENT recordings (no recording in both).
Validation = pipe-by-pipe cross-validation inside the training scenarios (script 02), used to choose the model settings.

## Limits (to write in the report, section "threats to validity")
Semi-synthetic data: scores show that the pipeline works, not the performance on real pipes. The real vibration comes from a laboratory
PVC pipe with a low-cost sensor, few physical leak cases; pressure and flow are simulated.
"""
    with open(os.path.join(os.path.dirname(args.out) or ".", "dataset_card.md"), "w", encoding="utf-8") as fh:
        fh.write(card)
    print("  wrote data/dataset_card.md (documents source and method)")


if __name__ == "__main__":
    main()
