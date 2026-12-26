# broker
 
Local Mosquitto broker for the Fog layer (Gantt 4.1, 4.2, 4.3).
 
The ESP32 simulation in Wokwi publishes on the public broker `broker.emqx.io`, so `mosquitto.conf` has a bridge
that copies our team's topics (`m2i2a/equipe23/edge/#`) into this broker. The Fog service and the dashboard read from here.
 
## Topics
 
- `m2i2a/equipe23/edge/telemetry` : periodic measurements (JSON)
- `m2i2a/equipe23/edge/alert` : leak alerts (JSON)
- `m2i2a/equipe23/edge/status` : node state (`online` / `offline`)
 
## Users
 
| user | access |
| --- | --- |
| esp32 | write `m2i2a/equipe23/edge/#` |
| fog | read `m2i2a/equipe23/edge/#`, write `m2i2a/equipe23/fog/#` |
| dash | read `m2i2a/equipe23/#` |
 
Anonymous connections are refused. The passwords used here (`esp32pass`, `fogpass`, `dashpass`) are test values for
the simulation, not for a real deployment.
 
## Run
 
The password file is not in the repository. Create it once, from this folder (Windows cmd):
 
```
docker run --rm -v "%cd%:/work" eclipse-mosquitto:2 sh -c "touch /work/passwd && mosquitto_passwd -b /work/passwd esp32 esp32pass && mosquitto_passwd -b /work/passwd fog fogpass && mosquitto_passwd -b /work/passwd dash dashpass"
```
 
On Linux or macOS use `$(pwd)` instead of `%cd%`. Then:
 
```
docker compose up -d
docker logs mosquitto
```
 
## Limits
 
`broker.emqx.io` has no authentication, so only the team number in the topic keeps our messages apart from other teams.
Users and ACL apply to this local broker only.
 