"""
04_check_export.py  -  checks that wokwi/model.h really contains the model you trained   (consistency check)

Run from the kit root folder:      python scripts/04_check_export.py

It READS the generated C header as text (so it checks the real file you will paste in Wokwi),
rebuilds the forest from the numbers inside it, and compares its answers with:
  1. the answers the export script wrote down (tests/host_vectors.csv),
  2. the float random forest of scikit-learn,
  3. the 40 test vectors of wokwi/test_vectors.h.
It prints PASS or FAIL. This is the "PC side" of the PC-vs-Wokwi consistency table of the report.
"""
import os
import re
import sys

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("exp", os.path.join(os.path.dirname(os.path.abspath(__file__)), "03_export_model.py"))
exp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exp)


def parse_arrays(path):
    txt = open(path, encoding="utf-8").read()
    out = {}
    for m in re.finditer(r"static const\s+\w+\s+(\w+)\s*\[[^\]]*\]\s*=\s*\{([^}]*)\}", txt):
        name, body = m.group(1), m.group(2)
        vals = [v.strip().rstrip("f") for v in body.replace("\n", " ").split(",") if v.strip()]
        out[name] = [float(v) if "." in v else int(v) for v in vals]
    return out


def main():
    for need in ["wokwi/model.h", "wokwi/test_vectors.h", "tests/host_vectors.csv", "models/rf_float.joblib"]:
        if not os.path.exists(need):
            raise SystemExit(f"{need} not found. Run scripts 01, 02, 03 first (from the kit root folder).")
    m = parse_arrays("wokwi/model.h")
    htxt = open("wokwi/model.h", encoding="utf-8").read()
    scales = [int(re.search(r"#define\s+" + n + r"\s+(\d+)", htxt).group(1)) for n in ("MODEL_SCALE_P", "MODEL_SCALE_VIB", "MODEL_SCALE_F")]
    print(f"input scales read from model.h: p x{scales[0]}, vib x{scales[1]}, f x{scales[2]}")
    arr = dict(roots=np.array(m["MODEL_ROOT"]), feat=np.array(m["MODEL_FEATURE"]), thr=np.array(m["MODEL_THRESH"]),
               left=np.array(m["MODEL_LEFT"]), right=np.array(m["MODEL_RIGHT"]), leaf=np.array(m["MODEL_LEAF"]))
    n_nodes = len(arr["feat"])
    assert all(len(arr[k]) == n_nodes for k in ["thr", "left", "right", "leaf"]), "arrays have different lengths"
    assert arr["left"].max() < n_nodes and arr["right"].max() < n_nodes, "a child index is out of range"
    size = n_nodes * 9 + len(arr["roots"]) * 2
    print(f"model.h read: {len(arr['roots'])} trees, {n_nodes} nodes, {size} bytes of constants ({size / 1024:.1f} KB)")

    hv = pd.read_csv("tests/host_vectors.csv")
    X = hv[["p", "vib", "f"]].to_numpy(dtype=float)
    cls, score = exp.predict_quantized(arr, X, scales)
    ok1 = int((cls == hv["expected_class"].to_numpy()).sum()), int((score == hv["expected_score"].to_numpy()).sum())
    forest = joblib.load("models/rf_float.joblib")
    fcls = forest.predict(X).astype(int)
    ok2 = int((cls == fcls).sum())
    tv = parse_arrays("wokwi/test_vectors.h")
    Xtv = np.c_[tv["TV_P"], tv["TV_VIB"], tv["TV_F"]]
    cls_tv, score_tv = exp.predict_quantized(arr, Xtv, scales)
    ok3 = int(((cls_tv == np.array(tv["TV_EXPECT_CLASS"])) & (score_tv == np.array(tv["TV_EXPECT_SCORE"]))).sum())

    n = len(hv)
    print(f"1) header vs expected answers : class {ok1[0]}/{n}   score {ok1[1]}/{n}")
    print(f"2) header vs float forest     : {ok2}/{n} same class  ({100 * ok2 / n:.2f} %)")
    print(f"3) header vs test_vectors.h   : {ok3}/{len(Xtv)} identical")
    good = ok1[0] == n and ok1[1] == n and ok3 == len(Xtv) and ok2 >= 0.995 * n
    print("RESULT:", "PASS" if good else "FAIL")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
