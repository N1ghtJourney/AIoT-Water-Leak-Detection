"""
make_mock_public_data.py  -  creates FAKE vibration files in the same layout as the public dataset
(Healthy/ and Defective/ folders, columns Time(ms),Ax(g),Ay(g),Az(g),Accel_Magnitude(g), several recordings per file).

ONLY to test that the scripts run (the real data is downloaded by scripts/00_get_real_vibration.py).
NEVER use results obtained from this mock data in your report.

Usage:  python tests/make_mock_public_data.py            (writes into data/public/ariyo_vibration)
"""
import os
import sys

import numpy as np

out = sys.argv[1] if len(sys.argv) > 1 else os.path.join("data", "public", "ariyo_vibration")
rng = np.random.default_rng(0)
for label, folder, sd in [("healthy", "Healthy", 0.004), ("leak", "Defective", 0.011)]:
    os.makedirs(os.path.join(out, folder), exist_ok=True)
    for span in (1, 2, 3):
        lines = ["Time(ms),Ax(g),Ay(g),Az(g),Accel_Magnitude(g)"]
        for rec in range(4):
            t = 0
            for _ in range(int(rng.integers(120, 200))):
                t += int(rng.integers(60, 80))                     # about 14 Hz
                a = np.array([0.02, -0.01, 0.99]) + rng.normal(0, sd * (1 + 0.3 * span / 3), 3)
                lines.append(f"{t},{a[0]:.4f},{a[1]:.4f},{a[2]:.4f},{np.sqrt((a ** 2).sum()):.4f}")
        name = f"span{span}.CSV" if label == "healthy" else f"Span{span}.CSV"
        with open(os.path.join(out, folder, name), "w") as fh:
            fh.write("\n".join(lines) + "\n")
print("mock files written to", out)
