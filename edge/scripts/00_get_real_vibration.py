"""
00_get_real_vibration.py  -  prepares the REAL vibration data (MPU6050 on a pipe) for the dataset      (task 6.1, optional but recommended)

Public dataset used (CC BY 4.0, please cite it in your report):
    T. O. Ariyo and A. Matthew, "Vibration-Based Pipeline Leak Detection Dataset Using Linear Discriminant Analysis (LDA)",
    Mendeley Data, V1, 2026, doi:10.17632/575fy2tm7k.1       https://data.mendeley.com/datasets/575fy2tm7k/1
    MPU6050 accelerometer on PVC pipe spans, one folder "Healthy" and one folder "Defective" (leaking), CSV files.

Run from the kit root folder:
    python scripts/00_get_real_vibration.py --download     try to download the files automatically (needs internet)
    python scripts/00_get_real_vibration.py                 only process the files you already put in data/public/ariyo_vibration/

If the automatic download fails: open the Mendeley page above, click "Download All", unzip it, and copy the folders
"Healthy" and "Defective" (with their .csv files) into  data/public/ariyo_vibration/ .  Then run the command without --download.

What it does: reads every CSV, finds the recordings (a new recording starts when the time goes back), converts the acceleration
to g, and cuts each recording into blocks of 10 readings (the same 10-reading window as the chip). For each block it keeps the
STANDARD DEVIATION of the acceleration magnitude (g) = the "vib" feature. Output: data/public/vib_windows.csv + a printed summary.
"""
import argparse
import glob
import io
import json
import os
import re
import sys
import urllib.request
import zipfile

import numpy as np
import pandas as pd

WIN = 10
SRC_DIR = os.path.join("data", "public", "ariyo_vibration")
OUT_CSV = os.path.join("data", "public", "vib_windows.csv")
ZIP_URL = "https://github.com/loteehenry/pipeline-leak-detection-ml/archive/refs/heads/main.zip"   # an unmodified CC BY copy of the raw CSVs


def download(url=ZIP_URL, dest=SRC_DIR):
    """Download the zip of a GitHub copy of the raw files and extract only the Healthy / Defective CSV files."""
    print(f"Downloading {url} ...")
    try:
        data = urllib.request.urlopen(url, timeout=60).read()
    except Exception as e:                                           # noqa: BLE001
        print(f"Download failed ({e}).\nDo it by hand: https://data.mendeley.com/datasets/575fy2tm7k/1  > Download All,\n"
              f"then copy the folders Healthy and Defective into {dest}")
        return False
    n = 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            low = name.lower()
            if low.endswith(".csv") and ("/healthy/" in low or "/defective/" in low) and "unused" not in low:
                label_dir = "Healthy" if "/healthy/" in low else "Defective"
                out = os.path.join(dest, label_dir, os.path.basename(name))
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, "wb") as fh:
                    fh.write(z.read(name))
                n += 1
    print(f"Extracted {n} CSV files into {dest}")
    return n > 0


def _norm(c):
    return re.sub(r"[^a-z0-9]", "", str(c).lower())


def read_file(path):
    """Returns (time_ms or None, magnitude in g, info string)."""
    df = pd.read_csv(path, sep=None, engine="python")
    cols = {_norm(c): c for c in df.columns}
    tcol = next((cols[k] for k in cols if "time" in k), None)
    mag = next((cols[k] for k in cols if "mag" in k), None)
    def axis(letter):                      # matches ax, ax(g), accx, accelx, acceleration_x, x ...
        pat = re.compile(r"^(a|acc|accel|acceleration)?" + letter + r"(g|ms2|mps2|raw)?$")
        return next((cols[k] for k in cols if pat.match(k) and "time" not in k), None)
    ax, ay, az = axis("x"), axis("y"), axis("z")
    if ax and ay and az:
        a = df[[ax, ay, az]].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
        m = np.sqrt((a ** 2).sum(axis=1))
    elif mag:
        m = pd.to_numeric(df[mag], errors="coerce").to_numpy(dtype=float)
    else:
        raise ValueError(f"no acceleration columns found in {path}; columns are {list(df.columns)}")
    t = pd.to_numeric(df[tcol], errors="coerce").to_numpy(dtype=float) if tcol else None
    ok = ~np.isnan(m)
    m = m[ok]
    t = t[ok] if t is not None else None
    med = float(np.median(m)) if len(m) else float("nan")
    if 0.5 < med < 1.6:
        unit, k = "g", 1.0
    elif 7.0 < med < 12.0:
        unit, k = "m/s2", 1 / 9.80665
    elif 6000 < med < 20000:
        unit, k = "raw LSB", 1 / (16384.0 if med > 12000 else 8192.0)
    else:
        unit, k = "assumed g", 1.0
    return t, m * k, f"unit {unit} (median magnitude {med:.3f})"


def split_recordings(t, n):
    """Indices [start, end) of each recording: a new recording starts where the time goes back."""
    if t is None or len(t) < 2:
        return [(0, n)]
    cuts = [0] + [i for i in range(1, len(t)) if t[i] < t[i - 1]] + [len(t)]
    return [(a, b) for a, b in zip(cuts[:-1], cuts[1:]) if b > a]


def auc(neg, pos):
    """Probability that a random leak window has a larger vibration than a random healthy window (0.5 = no information)."""
    neg, pos = np.asarray(neg), np.asarray(pos)
    allv = np.concatenate([neg, pos])
    ranks = pd.Series(allv).rank().to_numpy()
    rpos = ranks[len(neg):].sum()
    return float((rpos - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true", help="try to download the raw files first")
    ap.add_argument("--src", default=SRC_DIR)
    ap.add_argument("--out", default=OUT_CSV)
    args = ap.parse_args()
    if args.download:
        download(dest=args.src)
    files = sorted(glob.glob(os.path.join(args.src, "**", "*.csv"), recursive=True) + glob.glob(os.path.join(args.src, "**", "*.CSV"), recursive=True))
    files = sorted(set(files))
    if not files:
        print(f"No CSV file found in {args.src}.\nThe dataset will use the SYNTHETIC vibration model instead (the report must say so).\n"
              f"To use the real data: run with --download, or copy the Healthy and Defective folders there (see the top of this file).")
        return 1
    rows, rec_id, rates = [], 0, []
    for path in files:
        low = path.lower().replace("\\", "/")
        if "unused" in low:
            print(f"skipped (unused): {path}")
            continue
        if "defect" in low or "leak" in low:
            label = "leak"
        elif "health" in low:
            label = "healthy"
        else:
            print(f"skipped (cannot tell healthy from leaking in the path): {path}")
            continue
        stem = os.path.splitext(os.path.basename(path))[0].lower()
        group = re.sub(r"\D", "", stem) or stem                      # "span1" -> "1": the physical pipe span
        t, m, info = read_file(path)
        recs = split_recordings(t, len(m))
        print(f"{path}: {len(m)} readings, {len(recs)} recording(s), {info}")
        if t is not None and len(t) > 2:
            d = np.diff(t)
            d = d[d > 0]
            if len(d):
                rates.append(1000.0 / np.median(d))
        for a, b in recs:
            seg = m[a:b]
            for w in range(len(seg) // WIN):
                blk = seg[w * WIN:(w + 1) * WIN]
                rows.append((rec_id, group, label, w, float(np.std(blk))))
            rec_id += 1
    if not rows:
        print("No usable window found.")
        return 1
    out = pd.DataFrame(rows, columns=["recording", "group", "label", "window", "vib_std_g"])
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    out.to_csv(args.out, index=False, float_format="%.6f")
    print(f"\nSaved {args.out}: {len(out)} windows of {WIN} readings from {out['recording'].nunique()} recordings")
    if rates:
        print(f"estimated sampling rate of the files: about {np.median(rates):.1f} Hz (the chip samples at 10 Hz)")
    summ = out.groupby(["label", "group"])["vib_std_g"].agg(recordings=lambda s: 0, windows="count", median="median", p95=lambda s: s.quantile(0.95)).round(5)
    summ["recordings"] = out.groupby(["label", "group"])["recording"].nunique()
    print(summ.to_string())
    h, l = out[out.label == "healthy"]["vib_std_g"], out[out.label == "leak"]["vib_std_g"]
    if len(h) and len(l):
        print(f"\nHow well does vibration ALONE separate leak from healthy?  AUC = {auc(h, l):.3f}  (0.5 = not at all, 1.0 = perfectly)")
        print(f"median vibration: healthy {h.median():.5f} g   leak {l.median():.5f} g")
    print("\nCAUTION (limits of this public dataset, from its authors' description): very few physical leak cases, lab PVC spans,\n"
          "low-cost sensor, and healthy pipes were recorded at two flow rates but leaks at one: do not over-interpret.")
    json.dump(dict(source="Ariyo & Matthew 2026, doi:10.17632/575fy2tm7k.1", windows=len(out), recordings=int(out['recording'].nunique())),
              open(os.path.join(os.path.dirname(args.out), "vib_summary.json"), "w"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
