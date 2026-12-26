"""
run_all.py  -  runs steps 00 to 06 one after the other.
Run from the kit root folder:      python scripts/run_all.py            (add --download to fetch the real vibration data first)
"""
import os
import subprocess
import sys

STEPS = ["00_get_real_vibration.py", "01_make_dataset.py", "02_train_models.py", "03_export_model.py", "04_check_export.py", "05_make_replay_header.py", "06_demo_recipes.py"]
OPTIONAL = {"00_get_real_vibration.py"}      # no real data yet? the dataset then uses the synthetic vibration model
here = os.path.dirname(os.path.abspath(__file__))
for step in STEPS:
    print("\n" + "=" * 78 + f"\n  {step}\n" + "=" * 78)
    args = ["--download"] if step == "00_get_real_vibration.py" and "--download" in sys.argv else []
    code = subprocess.call([sys.executable, os.path.join(here, step)] + args)
    if code != 0 and step in OPTIONAL:
        print("(optional step: continuing without real vibration data)")
    elif code != 0:
        sys.exit(f"\nSTOP: {step} failed (exit code {code}). Read the message above.")
print("\nALL STEPS DONE. Next: copy the 8 files of the 'wokwi' folder into your Wokwi project.")
