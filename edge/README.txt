EDGE AND AI KIT  (water-leak AIoT project, Equipe 23, Jalon 3)  -  version 2
======================================================================================
Read docs/P1_Guide.pdf for the full explanation (every notion explained from zero). Quick start:

1) PC:     open the Anaconda Prompt, go to THIS folder (cd /d <path>), then
              pip install -r requirements.txt
              python scripts/run_all.py --download     (needs internet: fetches the REAL MPU6050 vibration data)
              python scripts/run_all.py                (without --download: synthetic vibration fallback)
   Colab:  upload notebooks/P1_Edge_AI_Colab.ipynb to colab.research.google.com, Runtime > Run all.
   Check in the output: "vibration source: REAL ..." (step 01) and "RESULT: PASS" (step 04).

2) Wokwi:  SAVE A COPY of your Jalon 2 project, then use the 8 files of the "wokwi" folder:
              sketch.ino, model.h, leak_logic.h, demo_config.h, test_vectors.h, replay_data.h, diagram.json, libraries.txt
   Keep model.h + test_vectors.h + replay_data.h + demo_config.h from the SAME run. Press Start.

3) MQTT:   pip install paho-mqtt
              python tools/mqtt_listener.py --team 23           (see what the chip publishes)
              python tools/edge_emulator.py --team 23 --dry-run (for Persons 2 and 3: same messages without Wokwi)

Always run Python commands from this folder (the kit root).
Folders: scripts (steps 00-06), wokwi (chip), tools, tests (optional PC checks), data/models/results (outputs of an example run
made with the SYNTHETIC vibration fallback), notebooks, docs.
