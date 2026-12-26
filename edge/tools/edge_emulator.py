"""
edge_emulator.py  -  pretends to be the ESP32 node: publishes the SAME JSON messages as sketch.ino
                     (for Person 2 and Person 3, to test the broker, the Fog service, the database and the dashboard
                      without waiting for Wokwi).

Install once:   pip install paho-mqtt
Try without any broker:         python tools/edge_emulator.py --team 05 --dry-run
Send to a broker:               python tools/edge_emulator.py --team 05 --host localhost --port 1883
With login:                     python tools/edge_emulator.py --team 05 --host localhost --user edge01 --password SECRET
Faster:                         add  --speed 10   (10 simulated seconds per real second)

It replays results/replay_expected.csv (the scripted demo: normal, leak, pump start, demand peak).
"""
import argparse
import csv
import json
import os
import sys
import time

NODE = "esp32-edge-01"
MODEL = "rf-int16-v1"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", required=True)
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--user", default="")
    ap.add_argument("--password", default="")
    ap.add_argument("--speed", type=float, default=1.0, help="1 = real time (1 row per second)")
    ap.add_argument("--loops", type=int, default=1, help="how many times to replay the demo")
    ap.add_argument("--dry-run", action="store_true", help="only print the messages, do not connect")
    args = ap.parse_args()

    csv_path = os.path.join("results", "replay_expected.csv")
    if not os.path.exists(csv_path):
        sys.exit("results/replay_expected.csv not found. Run scripts/05_make_replay_header.py first (from the kit root folder).")
    rows = list(csv.DictReader(open(csv_path)))
    base = f"m2i2a/equipe{args.team}/edge"

    client = None
    if not args.dry_run:
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            sys.exit("paho-mqtt is not installed. Run:  pip install paho-mqtt     (or use --dry-run)")
        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"{NODE}-emu-{args.team}")
        except AttributeError:
            client = mqtt.Client(client_id=f"{NODE}-emu-{args.team}")
        if args.user:
            client.username_pw_set(args.user, args.password)
        client.will_set(f"{base}/status", "offline", qos=1, retain=True)
        client.connect(args.host, args.port, keepalive=30)
        client.loop_start()
        client.publish(f"{base}/status", "online", qos=1, retain=True)

    def send(topic, payload, retain=False):
        text = json.dumps(payload, separators=(",", ":")) if isinstance(payload, dict) else payload
        print(f"{topic}  {text}")
        if client is not None:
            client.publish(topic, text, qos=1, retain=retain)

    t0 = time.time()
    uptime = 0
    for _ in range(args.loops):
        for i, r in enumerate(rows):
            uptime += 1
            now_ms = int((time.time() - t0) * 1000)
            common = dict(node=NODE, team=args.team)
            p, vib, f = float(r["p"]), float(r["vib"]), float(r["f"])
            if r["event"] in ("ALERT", "CLEARED"):
                send(f"{base}/alert", dict(**common, event="LEAK_ALERT" if r["event"] == "ALERT" else "LEAK_CLEARED",
                                            ts=now_ms, epoch=int(time.time()), y=1 if r["event"] == "ALERT" else 0, p=round(p, 2),
                                            vib=round(vib, 4), f=round(f, 1), score=int(r["score"]), model=MODEL))
            if uptime % 5 == 0:
                send(f"{base}/telemetry", dict(**common, ts=now_ms, epoch=int(time.time()), y=int(r["pred"]), p=round(p, 2), vib=round(vib, 4),
                                              f=round(f, 1), score=int(r["score"]),
                                              state="ALERT" if _state(rows, i) else "NORMAL", model=MODEL, uptime_s=uptime))
            if not args.dry_run:
                time.sleep(1.0 / args.speed)
    if client is not None:
        client.publish(f"{base}/status", "offline", qos=1, retain=True)
        time.sleep(0.5)
        client.loop_stop()
        client.disconnect()


def _state(rows, i):
    """True if an alert is active at row i (an ALERT event happened and no CLEARED event since)."""
    active = False
    for r in rows[:i + 1]:
        if r["event"] == "ALERT":
            active = True
        elif r["event"] == "CLEARED":
            active = False
    return active


if __name__ == "__main__":
    main()
