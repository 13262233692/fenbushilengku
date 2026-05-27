import json
import time
import random
from datetime import datetime
import paho.mqtt.client as mqtt

MQTT_BROKER = "localhost"
MQTT_PORT = 1883
MQTT_TOPIC = "coldstorage/sensors/data"

ROOMS = [
    {"room_id": "ROOM001", "name": "1号冷库", "rows": 5, "cols": 8},
    {"room_id": "ROOM002", "name": "2号冷库", "rows": 4, "cols": 6},
    {"room_id": "ROOM003", "name": "3号冷库", "rows": 6, "cols": 10},
]

BASE_TEMPS = {"ROOM001": -18, "ROOM002": -22, "ROOM003": -25}

sensor_readings = {}

for room in ROOMS:
    for r in range(room["rows"]):
        for c in range(room["cols"]):
            sensor_id = f"{room['room_id']}_R{r}_C{c}"
            sensor_readings[sensor_id] = {
                "room": room,
                "row": r,
                "col": c,
                "base_temp": BASE_TEMPS[room["room_id"]],
                "temp": BASE_TEMPS[room["room_id"]] + random.uniform(-1, 1),
                "humidity": random.uniform(60, 80),
            }


def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("模拟数据发送器已连接到 MQTT Broker")
    else:
        print(f"连接失败，错误码: {rc}")


def generate_anomaly(sensor_id):
    sensor = sensor_readings[sensor_id]
    if random.random() < 0.1:
        anomaly_type = random.choice(["SPIKE", "GRADUAL"])
        if anomaly_type == "SPIKE":
            sensor["temp"] += random.choice([3, -3])
        else:
            sensor["temp"] += random.choice([1.5, -1.5])
        return True
    return False


def publish_sensor_data(client):
    for sensor_id, sensor in sensor_readings.items():
        sensor["temp"] = max(-30, min(10, sensor["temp"] + random.uniform(-0.2, 0.2)))
        sensor["humidity"] = max(40, min(95, sensor["humidity"] + random.uniform(-1, 1)))

        generate_anomaly(sensor_id)

        payload = {
            "room_id": sensor["room"]["room_id"],
            "sensor_id": sensor_id,
            "temperature": round(sensor["temp"], 2),
            "humidity": round(sensor["humidity"], 2),
            "row": sensor["row"],
            "col": sensor["col"],
            "timestamp": datetime.now().isoformat(),
        }

        client.publish(
            f"coldstorage/sensors/{sensor['room']['room_id']}/{sensor_id}",
            json.dumps(payload),
            qos=1,
        )

        print(f"发送: {sensor_id} - {payload['temperature']}°C, {payload['humidity']}%")


def main():
    client = mqtt.Client(client_id="simulated_sensor_publisher")
    client.on_connect = on_connect

    try:
        client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
        client.loop_start()

        print("开始发送模拟数据... (Ctrl+C 停止)")
        while True:
            publish_sensor_data(client)
            time.sleep(2)

    except KeyboardInterrupt:
        print("\n停止发送...")
        client.loop_stop()
        client.disconnect()
    except Exception as e:
        print(f"错误: {e}")
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
