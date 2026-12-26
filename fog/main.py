"""
main.py - Fog gateway, version 2 (aligned with the Edge firmware of Person 1).

MQTT side : subscribes to  <TOPIC_BASE>/telemetry, /alert, /status  (QoS 1)
Forward   : every message is sent by HTTP POST to CLOUD_URL as JSON
            {"type": "alert" | "telemetry" | "status", ...fields of the message}
REST side : GET /health, /alerts, /telemetry, /status
            POST /predict  (p, vib, f -> y)      POST /event (manual test)

Settings come from environment variables (nothing secret in the code):
  MQTT_HOST, MQTT_PORT, MQTT_USER, MQTT_PASS, TOPIC_BASE, CLOUD_URL, MODEL_PATH

Run (from the fog folder):  uvicorn main:app --host 0.0.0.0 --port 8000
"""
import json
import os
import threading
from collections import deque

import paho.mqtt.client as mqtt
import requests
from fastapi import Body, FastAPI
from pydantic import BaseModel

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASS = os.getenv("MQTT_PASS", "")
TOPIC_BASE = os.getenv("TOPIC_BASE", "m2i2a/equipe23/edge")
CLOUD_URL = os.getenv("CLOUD_URL", "")
MODEL_PATH = os.getenv("MODEL_PATH", "model.joblib")

TOPICS = {
    "telemetry": f"{TOPIC_BASE}/telemetry",
    "alert": f"{TOPIC_BASE}/alert",
    "status": f"{TOPIC_BASE}/status",
}
KIND_OF_TOPIC = {t: k for k, t in TOPICS.items()}

alerts = deque(maxlen=100)
telemetry = deque(maxlen=200)
status_last = {}

# ---- decision: simple rule, or a Python model if a file is present -----------
model = None
if os.path.exists(MODEL_PATH) and MODEL_PATH.endswith((".joblib", ".pkl")):
    import joblib
    model = joblib.load(MODEL_PATH)


def decide(p: float, vib: float, f: float) -> int:
    """1 = leak, 0 = no leak. Feature order: p, vib, f"""
    if model is not None:
        return int(model.predict([[p, vib, f]])[0])
    return int(p < 2.5 and vib > 0.5)


# ---- shared logic -------------------------------------------------------------
def forward(kind: str, data: dict) -> bool:
    if not CLOUD_URL:
        return False
    try:
        requests.post(CLOUD_URL, json={"type": kind, **data}, timeout=3)
        return True
    except requests.RequestException as e:
        print("[fog] cloud not reachable:", e)
        return False


def handle(kind: str, data: dict) -> dict:
    if kind == "alert":
        alerts.append(data)
    elif kind == "telemetry":
        telemetry.append(data)
    elif kind == "status":
        status_last.clear()
        status_last.update(data)
    return {"type": kind, "forwarded": forward(kind, data)}


def handle_message(topic: str, payload: bytes):
    """Called for every MQTT message. Never crashes on a bad message."""
    kind = KIND_OF_TOPIC.get(topic)
    if kind is None:
        return None
    text = payload.decode(errors="replace").strip()
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError
    except ValueError:
        if kind == "status":                 # e.g. plain "online" / "offline"
            data = {"state": text}
        else:
            print("[fog] bad JSON ignored on", topic, ":", text[:60])
            return None
    return handle(kind, data)


# ---- REST side ---------------------------------------------------------------
app = FastAPI(title="Fog gateway")


class Sample(BaseModel):
    p: float
    vib: float
    f: float


@app.get("/health")
def health():
    return {"ok": True, "decision": "model" if model is not None else "rule",
            "topic_base": TOPIC_BASE, "cloud_url_set": bool(CLOUD_URL)}


@app.post("/predict")
def predict(s: Sample):
    return {"y": decide(s.p, s.vib, s.f),
            "source": "model" if model is not None else "rule"}


@app.post("/event")
def post_event(body: dict = Body(...)):
    """Manual test: {"type": "alert", "y": 1, "p": 1.2, ...}"""
    kind = body.pop("type", "alert")
    return handle(kind, body)


@app.get("/alerts")
def get_alerts():
    return list(alerts)


@app.get("/telemetry")
def get_telemetry():
    return list(telemetry)[-50:]


@app.get("/status")
def get_status():
    return status_last


# ---- MQTT side ---------------------------------------------------------------
def on_connect(client, userdata, flags, reason_code, properties):
    print("[fog] connected to broker, code:", reason_code)
    client.subscribe([(t, 1) for t in TOPICS.values()])


def on_message(client, userdata, msg):
    print("[fog] message", msg.topic, msg.payload[:80])
    handle_message(msg.topic, msg.payload)


def start_mqtt():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=10)
    client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
    client.loop_start()
    return client


@app.on_event("startup")
def startup():
    if os.getenv("DISABLE_MQTT") != "1":
        threading.Thread(target=start_mqtt, daemon=True).start()
