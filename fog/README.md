# fog

Small FastAPI service for the Fog layer (Gantt 4.2, 6.4).

It subscribes to the three edge topics on the local broker and keeps the latest messages in memory. For every telemetry
message it runs its own decision (the model file if it loads, otherwise the firmware rule), compares it with the Edge
decision and publishes the result on `m2i2a/equipe23/fog/resultats`. If `CLOUD_URL` is set, every message is also sent
there with an HTTP POST.

## Run

```
pip install -r requirements.txt
set MQTT_HOST=localhost
set MQTT_USER=fog
set MQTT_PASS=fogpass
uvicorn main:app --host 0.0.0.0 --port 8000
```

`[fog] connected to broker, code: Success` means the login worked. Interactive docs are at `http://localhost:8000/docs`.
With the root `docker-compose.yml` the service starts by itself.

## Routes

| route | what it does |
| --- | --- |
| GET /health | service state, rule or model, and a note if the model did not load cleanly |
| POST /predict | `{"p":..,"vib":..,"f":..}` returns `{"y":0 or 1,"source":"rule" or "model"}` |
| GET /results | Fog decision for each telemetry message, and how often it equals the Edge decision |
| GET /alerts | last 100 alerts |
| GET /telemetry | last 50 measurements |
| GET /status | last node status |
| POST /event | inject a message by hand, for tests |

## Settings

| variable | default |
| --- | --- |
| MQTT_HOST, MQTT_PORT | localhost, 1883 |
| MQTT_USER, MQTT_PASS | empty |
| TOPIC_BASE | m2i2a/equipe23/edge |
| FOG_BASE | m2i2a/equipe23/fog |
| CLOUD_URL | empty |
| MODEL_PATH | model.joblib |

In Docker, `MODEL_PATH` points to `ai/models/rf_float.joblib`. The model takes the inputs in the order `p`, `vib`, `f`.
It must be loaded with the same scikit-learn version it was trained with, so `requirements.txt` pins that version. If the
file does not load, the service uses the rule (pressure below 2.5 bar and vibration above 0.5 g) and `/health` says why.

Messages are only kept in memory, so they are lost when the service restarts.
