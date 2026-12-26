# fog

Small FastAPI service for the Fog layer (Gantt 4.2, 6.4).

It subscribes to the three edge topics on the local broker, keeps the latest messages in memory and forwards each one
to the cloud part with an HTTP POST. It also has a `/predict` route.

## Run

```
pip install -r requirements.txt
set MQTT_HOST=localhost
set MQTT_USER=fog
set MQTT_PASS=fogpass
uvicorn main:app --host 0.0.0.0 --port 8000
```

`[fog] connected to broker, code: Success` means the login worked. Interactive docs are at `http://localhost:8000/docs`.

## Routes

| route | what it does |
| --- | --- |
| GET /health | service state, and whether the decision comes from the rule or a model |
| POST /predict | `{"p":..,"vib":..,"f":..}` returns `{"y":0 or 1,"source":"rule" or "model"}` |
| GET /alerts | last 100 alerts |
| GET /telemetry | last 50 measurements |
| GET /status | last node status |
| POST /event | inject a message by hand, for tests |

## Forwarding

If `CLOUD_URL` is set, every message is sent there as JSON with a `type` field (`alert`, `telemetry` or `status`):

```json
{"type": "alert", "node": "esp32-edge-01", "y": 1, "p": 4.1, "vib": 0.08, "f": 12.5}
```

## Settings

| variable | default |
| --- | --- |
| MQTT_HOST, MQTT_PORT | localhost, 1883 |
| MQTT_USER, MQTT_PASS | empty |
| TOPIC_BASE | m2i2a/equipe23/edge |
| CLOUD_URL | empty |
| MODEL_PATH | model.joblib |

Without a model file, `/predict` uses the firmware rule (pressure below 2.5 bar and vibration above 0.5 g). A model file
must take the inputs in the order `p`, `vib`, `f`.

Messages are only kept in memory, so they are lost when the service restarts.