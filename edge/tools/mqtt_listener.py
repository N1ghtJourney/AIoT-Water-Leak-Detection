"""
mqtt_listener.py  -  shows on your PC every message the Wokwi ESP32 publishes     (proof for the report + help for Person 2)

Install once:   pip install paho-mqtt
Run:            python tools/mqtt_listener.py --team 05
Options:        --host broker.emqx.io --port 1883 --user NAME --password SECRET

It subscribes to   m2i2a/equipe<TEAM>/edge/#   and prints each JSON message in a readable way.
Press Ctrl+C to stop.
"""
import argparse
import json
import sys
import time

try:
    import paho.mqtt.client as mqtt
except ImportError:
    sys.exit("paho-mqtt is not installed. Run:  pip install paho-mqtt")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", required=True, help='your team number as written in TEAM_ID of sketch.ino, e.g. "05"')
    ap.add_argument("--host", default="broker.emqx.io")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--user", default="")
    ap.add_argument("--password", default="")
    args = ap.parse_args()
    topic = f"m2i2a/equipe{args.team}/edge/#"

    # paho-mqtt 2.x needs the callback API version, paho-mqtt 1.x does not know it
    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"listener-{int(time.time()) % 100000}")
    except AttributeError:
        client = mqtt.Client(client_id=f"listener-{int(time.time()) % 100000}")
    if args.user:
        client.username_pw_set(args.user, args.password)

    def on_connect(client, userdata, flags, reason_code, properties=None):
        print(f"connected to {args.host}:{args.port} (result: {reason_code}); subscribing to {topic}")
        client.subscribe(topic, qos=1)

    def on_message(client, userdata, msg):
        raw = msg.payload.decode("utf-8", errors="replace")
        stamp = time.strftime("%H:%M:%S")
        try:
            data = json.loads(raw)
            if "event" in data:
                print(f"[{stamp}] ALERT  {msg.topic}: {data['event']}  y={data.get('y')} p={data.get('p')} vib={data.get('vib')} f={data.get('f')} score={data.get('score')}")
            else:
                print(f"[{stamp}] DATA   {msg.topic}: state={data.get('state')} y={data.get('y')} score={data.get('score')} "
                      f"p={data.get('p')} vib={data.get('vib')} f={data.get('f')}")
        except ValueError:
            print(f"[{stamp}] TEXT   {msg.topic}: {raw}")        # e.g. 'online' / 'offline' on the status topic

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.host, args.port, keepalive=30)
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        print("bye")


if __name__ == "__main__":
    main()
