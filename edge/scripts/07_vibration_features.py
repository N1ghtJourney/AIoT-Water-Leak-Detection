"""
07_vibration_features.py  -  which vibration feature separates LEAK from HEALTHY best on the REAL recordings?

Why: with the real MPU6050 data, the feature used so far (standard deviation of the acceleration MAGNITUDE over 10 readings)
separates leak from healthy badly on a pipe span the model has never seen. The magnitude |a| = sqrt(x^2+y^2+z^2) is almost
blind to vibration that is perpendicular to gravity. This script compares several features that the chip can compute with
10 readings, and tests each one the honest way: "leave one pipe span out" (the threshold is learned on the other spans and
applied to the span that was held out).

Run from the kit root folder (the raw CSV files must be in data/public/ariyo_vibration):
        python scripts/07_vibration_features.py
It only READS the data and prints a table. Copy the table into your answer/report. It changes nothing in the kit.

Columns of the table:
  AUC all      probability that a random LEAK block vibrates more than a random HEALTHY block (0.5 = no information)
  AUC span k   the same, inside pipe span k only
  LOSO bal.acc balanced accuracy when the threshold is learned on the other spans (0.5 = guessing, 1.0 = perfect)
"""
import glob
import os
import re
import sys

import numpy as np
import pandas as pd

WIN = 10
SRC = os.path.join("data", "public", "ariyo_vibration")


def _norm(c):
    return re.sub(r"[^a-z0-9]", "", str(c).lower())


def read_xyz(path):
    """Returns (time or None, array n x 3 in g) or (time, None) when only a magnitude column exists."""
    df = pd.read_csv(path, sep=None, engine="python")
    cols = {_norm(c): c for c in df.columns}
    tcol = next((cols[k] for k in cols if "time" in k), None)

    def axis(letter):
        pat = re.compile(r"^(a|acc|accel|acceleration)?" + letter + r"(g|ms2|mps2|raw)?$")
        return next((cols[k] for k in cols if pat.match(k) and "time" not in k), None)
    ax, ay, az = axis("x"), axis("y"), axis("z")
    t = pd.to_numeric(df[tcol], errors="coerce").to_numpy(dtype=float) if tcol else None
    if not (ax and ay and az):
        return t, None
    a = df[[ax, ay, az]].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
    ok = ~np.isnan(a).any(axis=1)
    a = a[ok]
    t = t[ok] if t is not None else None
    med = float(np.median(np.sqrt((a ** 2).sum(axis=1))))
    if 7.0 < med < 12.0:
        a = a / 9.80665
    elif 6000 < med < 20000:
        a = a / (16384.0 if med > 12000 else 8192.0)
    return t, a


def split_recordings(t, n):
    if t is None or len(t) < 2:
        return [(0, n)]
    cuts = [0] + [i for i in range(1, len(t)) if t[i] < t[i - 1]] + [len(t)]
    return [(a, b) for a, b in zip(cuts[:-1], cuts[1:]) if b > a]


def features(blk):
    """blk: 10 x 3 array in g. Every feature can be computed on the ESP32 with 10 readings."""
    mag = np.sqrt((blk ** 2).sum(axis=1))
    d = np.abs(np.diff(blk, axis=0)).mean(axis=0)               # mean absolute successive difference of each axis
    return {
        "std_mag (current)": float(np.std(mag)),
        "std_axes": float(np.sqrt(np.var(blk, axis=0).sum())),   # sqrt(var x + var y + var z): sees every direction
        "jerk_mag": float(np.abs(np.diff(mag)).mean()),
        "jerk_axes": float(np.sqrt((d ** 2).sum())),
        "ptp_mag": float(mag.max() - mag.min()),
        "std_x only": float(np.std(blk[:, 0])),
        "std_y only": float(np.std(blk[:, 1])),
        "std_z only": float(np.std(blk[:, 2])),
    }


def auc(neg, pos):
    neg, pos = np.asarray(neg), np.asarray(pos)
    if len(neg) == 0 or len(pos) == 0:
        return float("nan")
    r = pd.Series(np.concatenate([neg, pos])).rank().to_numpy()
    return float((r[len(neg):].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def best_threshold(h, l):
    """Threshold and direction maximizing the balanced accuracy on the training blocks."""
    sign = 1 if np.median(l) >= np.median(h) else -1
    cand = np.unique(np.concatenate([h, l]))
    best = (0.0, cand[0])
    for th in cand:
        tpr = np.mean(sign * l >= sign * th)
        tnr = np.mean(sign * h < sign * th)
        if (tpr + tnr) / 2 > best[0]:
            best = ((tpr + tnr) / 2, th)
    return sign, best[1]


def main():
    files = sorted(set(glob.glob(os.path.join(SRC, "**", "*.csv"), recursive=True) + glob.glob(os.path.join(SRC, "**", "*.CSV"), recursive=True)))
    if not files:
        sys.exit(f"No CSV found in {SRC}. Run  python scripts/00_get_real_vibration.py --download  first.")
    rows = []
    for path in files:
        low = path.lower().replace("\\", "/")
        if "unused" in low:
            continue
        label = "leak" if ("defect" in low or "leak" in low) else ("healthy" if "health" in low else None)
        if label is None:
            continue
        stem = os.path.splitext(os.path.basename(path))[0].lower()
        group = re.sub(r"\D", "", stem) or stem
        t, a = read_xyz(path)
        if a is None:
            print(f"skipped (no x, y, z columns, only a magnitude): {path}")
            continue
        for rec, (s, e) in enumerate(split_recordings(t, len(a))):
            seg = a[s:e]
            for w in range(len(seg) // WIN):
                f = features(seg[w * WIN:(w + 1) * WIN])
                rows.append(dict(label=label, group=group, file=os.path.basename(path), rec=f"{os.path.basename(path)}#{rec}", **f))
    if not rows:
        sys.exit("No usable block found.")
    df = pd.DataFrame(rows)
    feats = [c for c in df.columns if c not in ("label", "group", "file", "rec")]
    spans = sorted(df["group"].unique())
    print(f"{len(df)} blocks of {WIN} readings; spans: {spans}")
    print(df.groupby(["label", "group"]).size().unstack(fill_value=0).to_string(), "\n")

    out = []
    for f in feats:
        row = {"feature": f}
        h, l = df[df.label == "healthy"][f].to_numpy(), df[df.label == "leak"][f].to_numpy()
        row["AUC all"] = auc(h, l)
        for g in spans:
            sub = df[df.group == g]
            row[f"AUC span {g}"] = auc(sub[sub.label == "healthy"][f], sub[sub.label == "leak"][f])
        accs = []
        for g in spans:                                          # leave-one-span-out
            tr, te = df[df.group != g], df[df.group == g]
            htr, ltr = tr[tr.label == "healthy"][f].to_numpy(), tr[tr.label == "leak"][f].to_numpy()
            hte, lte = te[te.label == "healthy"][f].to_numpy(), te[te.label == "leak"][f].to_numpy()
            if min(len(htr), len(ltr), len(hte), len(lte)) == 0:
                continue
            sign, th = best_threshold(htr, ltr)
            accs.append((np.mean(sign * lte >= sign * th) + np.mean(sign * hte < sign * th)) / 2)
        row["LOSO bal.acc"] = float(np.mean(accs)) if accs else float("nan")
        out.append(row)
    res = pd.DataFrame(out).sort_values("LOSO bal.acc", ascending=False)
    pd.set_option("display.width", 200)
    print(res.round(3).to_string(index=False))
    best = res.iloc[0]
    print(f"\nBest feature by leave-one-span-out balanced accuracy: {best['feature']}  ({best['LOSO bal.acc']:.3f}; 0.5 = guessing)")
    cur = res[res.feature == "std_mag (current)"].iloc[0]
    print(f"Current feature (std_mag): {cur['LOSO bal.acc']:.3f}")
    print("Medians (g)  healthy | leak   for the best feature:")
    print(df.groupby(["group", "label"])[best["feature"]].median().unstack().round(4).to_string())


if __name__ == "__main__":
    main()
