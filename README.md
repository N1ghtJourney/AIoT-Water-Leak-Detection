# AIoT water leak detection - Equipe 23

Simulated pipe monitoring. An ESP32 (Wokwi) measures pressure, vibration and flow and decides locally if there is a
leak. The result goes through an MQTT broker to a Fog service, then to Node-RED, InfluxDB and Grafana.

```
ESP32 (Wokwi) -> broker.emqx.io -> bridge -> local Mosquitto -> Fog service -> Node-RED -> InfluxDB -> Grafana
```

| folder | content |
| --- | --- |
| edge | firmware for Wokwi, dataset and training scripts, MQTT tools |
| ia | trained models and results |
| broker | Mosquitto config, users and access rules |
| fog | FastAPI service: Fog decision and REST routes |
| cloud | Node-RED flow |

## Start

Docker Desktop must be running.

1. Copy `.env.example` to `.env` and write your own two values.
2. Create the broker password file once. In a Command Prompt, from the repository root:

```
cd broker
docker run --rm -v "%cd%:/work" eclipse-mosquitto:2 sh -c "touch /work/passwd && mosquitto_passwd -b /work/passwd esp32 esp32pass && mosquitto_passwd -b /work/passwd fog fogpass && mosquitto_passwd -b /work/passwd dash dashpass"
cd ..
```

On Linux or macOS use `$(pwd)` instead of `%cd%`. Without this file Docker creates a folder called `passwd` and the broker
does not start.

3. Start everything:

```
docker compose up -d --build
docker compose ps
```

| service | address |
| --- | --- |
| Fog (REST docs) | http://localhost:8000/docs |
| Node-RED | http://localhost:1880 |
| Grafana | http://localhost:3000 |
| InfluxDB | http://localhost:8086 |
| MQTT broker | localhost:1883 |

The MQTT users are test accounts for the simulation. A real deployment would use strong passwords and TLS.

## First start of Node-RED

Grafana is set up by itself (data source and dashboard are in `cloud/grafana`). Node-RED passwords are not in the
repository, so they are typed once at http://localhost:1880:

- Double-click the Mosquitto broker node, Security tab: user `dash`, password `dashpass`.
- Double-click the InfluxDB node: the token is the value of `INFLUX_TOKEN` from your `.env`.

Then click Deploy. The dashboard is at http://localhost:3000 (first login `admin` / `admin`).

## Test without Wokwi

```
cd edge
pip install paho-mqtt
python tools/edge_emulator.py --team 23 --host localhost --user esp32 --password esp32pass
```

Then check `http://localhost:8000/telemetry`, `http://localhost:8000/results` and the Grafana dashboard.

To see every message on the broker:

```
docker exec mosquitto mosquitto_sub -h localhost -u dash -P dashpass -t "m2i2a/equipe23/#" -v
```

## Limits

- The ESP32 in Wokwi publishes to the public broker `broker.emqx.io` without a login. Authentication and access rules
  apply to the local broker only.
- The data is semi-synthetic. Results are simulation results, not measurements on a real pipe.
