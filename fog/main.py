"""
main.py - Fog gateway, version 3.

MQTT in   : <TOPIC_BASE>/telemetry, /alert, /status   (QoS 1)
Decision  : for every telemetry message the Fog runs its own model (or the rule)
            and publishes the comparison on <FOG_BASE>/resultats
REST      : GET /health /alerts /telemetry /status /results
            POST /predict (p, vib, f -> y)    POST /event (manual test)
Forward   : if CLOUD_URL is set, every message is also POSTed there as JSON

Settings are environment variables, nothing secret is in the code:
  MQTT_HOST, MQTT_PORT, MQTT_USER, MQTT_PASS, TOPIC_BASE, FOG_BASE, CLOUD_URL, MODEL_PATH

Run (from the fog folder):  uvicorn main:app --host 0.0.0.0 --port 8000
"""
import json
import os
import threading
import time
import warnings
from collections import deque

import paho.mqtt.client as mqtt
import requests
from fastapi import Body, FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASS = os.getenv("MQTT_PASS", "")
TOPIC_BASE = os.getenv("TOPIC_BASE", "m2i2a/equipe23/edge")
FOG_BASE = os.getenv("FOG_BASE", TOPIC_BASE.rsplit("/", 1)[0] + "/fog")
CLOUD_URL = os.getenv("CLOUD_URL", "")
MODEL_PATH = os.getenv("MODEL_PATH", "model.joblib")

TOPICS = {
    "telemetry": f"{TOPIC_BASE}/telemetry",
    "alert": f"{TOPIC_BASE}/alert",
    "status": f"{TOPIC_BASE}/status",
}
KIND_OF_TOPIC = {t: k for k, t in TOPICS.items()}
RESULT_TOPIC = f"{FOG_BASE}/resultats"

alerts = deque(maxlen=100)
telemetry = deque(maxlen=200)
results = deque(maxlen=500)
status_last = {}
mqtt_client = None

# ---- decision: the model file if it loads, otherwise the firmware rule -------
model = None
model_note = ""
warnings.filterwarnings("ignore", message="X does not have valid feature names")

if os.path.exists(MODEL_PATH):
    if MODEL_PATH.endswith((".joblib", ".pkl")):
        try:
            import joblib
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                model = joblib.load(MODEL_PATH)
            if caught:
                model_note = str(caught[0].message)[:200]
        except Exception as e:  # wrong scikit-learn version, damaged file ...
            model_note = f"not loaded: {type(e).__name__}: {e}"[:200]
            print("[fog] model", MODEL_PATH, model_note, "- using the rule")
    else:
        model_note = "not loaded: only .joblib or .pkl files are supported"
        print("[fog]", MODEL_PATH, model_note)


def decision_source() -> str:
    return "model" if model is not None else "rule"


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


def fog_result(data: dict):
    """Run the Fog decision on one telemetry message and compare it with the Edge."""
    try:
        p, vib, f = float(data["p"]), float(data["vib"]), float(data["f"])
    except (KeyError, TypeError, ValueError):
        return None
    res = {"epoch": int(time.time()), "p": p, "vib": vib, "f": f,
           "y_fog": decide(p, vib, f), "decision": decision_source()}
    try:
        res["y_edge"] = int(data["y"])
        res["agree"] = res["y_edge"] == res["y_fog"]
    except (KeyError, TypeError, ValueError):
        pass
    return res


def publish_result(res: dict):
    if mqtt_client is None:
        return
    try:
        mqtt_client.publish(RESULT_TOPIC, json.dumps(res), qos=1)
    except Exception as e:
        print("[fog] could not publish result:", e)


def handle(kind: str, data: dict) -> dict:
    if kind in ("alert", "telemetry"):
        data["received"] = int(time.time())     # when the Fog got it (shown on the web page)
    if kind == "alert":
        alerts.append(data)
    elif kind == "telemetry":
        telemetry.append(data)
        res = fog_result(data)
        if res is not None:
            results.append(res)
            publish_result(res)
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


@app.get("/", include_in_schema=False)
def home():
    """The status page (static/index.html)."""
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "index.html"))


@app.get("/health")
def health():
    return {"ok": True, "decision": decision_source(), "model_file": MODEL_PATH,
            "model_note": model_note, "topic_base": TOPIC_BASE,
            "result_topic": RESULT_TOPIC, "cloud_url_set": bool(CLOUD_URL)}


@app.post("/predict")
def predict(s: Sample):
    return {"y": decide(s.p, s.vib, s.f), "source": decision_source()}


@app.post("/event")
def post_event(body: dict = Body(...)):
    """Manual test: {"type": "telemetry", "y": 0, "p": 4.1, "vib": 0.05, "f": 12.5}"""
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


@app.get("/results")
def get_results():
    """Fog decision for each telemetry message, and how often it equals the Edge decision."""
    compared = [r for r in results if "agree" in r]
    agree = sum(1 for r in compared if r["agree"])
    return {"count": len(results), "compared": len(compared),
            "agreement": round(agree / len(compared), 4) if compared else None,
            "last": list(results)[-50:]}


# ---- MQTT side ---------------------------------------------------------------
def on_connect(client, userdata, flags, reason_code, properties):
    print("[fog] connected to broker, code:", reason_code)
    client.subscribe([(t, 1) for t in TOPICS.values()])


def on_message(client, userdata, msg):
    print("[fog] message", msg.topic, msg.payload[:80])
    try:
        handle_message(msg.topic, msg.payload)
    except Exception as e:  # one bad message must not stop the service
        print("[fog] error while handling", msg.topic, ":", e)


def start_mqtt():
    global mqtt_client
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=10)
    mqtt_client = client
    client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
    client.loop_start()


@app.on_event("startup")
def startup():
    if os.getenv("DISABLE_MQTT") != "1":
        threading.Thread(target=start_mqtt, daemon=True).start()
