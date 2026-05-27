import json
import paho.mqtt.client as mqtt
from django.conf import settings
from data_ingestion.models import ColdRoom, SensorData, TemperatureAnomaly
from data_ingestion.anomaly_detector import detector
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from datetime import datetime
from data_ingestion.tasks import process_anomaly_autotune


class MQTTDataIngestionService:
    def __init__(self):
        self.client = mqtt.Client(
            client_id="cold_storage_ingestion",
            protocol=mqtt.MQTTv311,
        )
        if settings.MQTT_USERNAME:
            self.client.username_pw_set(
                settings.MQTT_USERNAME,
                settings.MQTT_PASSWORD,
            )
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect

    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            print(f"[MQTT] 已连接到 Broker {settings.MQTT_BROKER}:{settings.MQTT_PORT}")
            client.subscribe(settings.MQTT_TOPIC, qos=1)
            print(f"[MQTT] 已订阅主题: {settings.MQTT_TOPIC}")
        else:
            print(f"[MQTT] 连接失败，错误码: {rc}")

    def on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode('utf-8'))
            self.process_sensor_data(payload)
        except json.JSONDecodeError as e:
            print(f"[MQTT] JSON 解析失败: {e}")
        except Exception as e:
            print(f"[MQTT] 数据处理异常: {e}")

    def on_disconnect(self, client, userdata, rc):
        if rc != 0:
            print(f"[MQTT] 意外断开连接，错误码: {rc}")

    def process_sensor_data(self, payload):
        room_id = payload.get('room_id')
        sensor_id = payload.get('sensor_id')
        temperature = payload.get('temperature')
        humidity = payload.get('humidity')
        row = payload.get('row', 0)
        col = payload.get('col', 0)
        timestamp = datetime.fromisoformat(payload.get('timestamp')) if payload.get('timestamp') else datetime.now()

        if not all([room_id, sensor_id, temperature is not None, humidity is not None]):
            print(f"[MQTT] 数据不完整: {payload}")
            return

        room, _ = ColdRoom.objects.get_or_create(
            room_id=room_id,
            defaults={'name': f'冷库 {room_id}'}
        )

        SensorData.objects.create(
            room=room,
            sensor_id=sensor_id,
            temperature=float(temperature),
            humidity=float(humidity),
            row_position=row,
            col_position=col,
            timestamp=timestamp,
        )

        anomaly_result = detector.add_data(sensor_id, float(temperature), timestamp)

        anomaly_instance = None
        if anomaly_result:
            anomaly_instance = TemperatureAnomaly.objects.create(
                room=room,
                sensor_id=anomaly_result['sensor_id'],
                anomaly_type=anomaly_result['anomaly_type'],
                previous_temp=anomaly_result['previous_temp'],
                current_temp=anomaly_result['current_temp'],
                temp_change=anomaly_result['temp_change'],
                threshold=anomaly_result['threshold'],
                window_size=anomaly_result['window_size'],
                timestamp=timestamp,
            )
            print(f"[异常检测] {anomaly_result['anomaly_type']}: {sensor_id} 变化 {anomaly_result['temp_change']}°C")

            process_anomaly_autotune.delay(anomaly_instance.id)

        self.broadcast_update(room_id, payload, anomaly_result, anomaly_instance.id if anomaly_instance else None)

    def broadcast_update(self, room_id, payload, anomaly, anomaly_id=None):
        try:
            channel_layer = get_channel_layer()
            message = {
                'type': 'sensor_update',
                'data': {
                    'room_id': room_id,
                    'sensor_id': payload.get('sensor_id'),
                    'temperature': payload.get('temperature'),
                    'humidity': payload.get('humidity'),
                    'row': payload.get('row', 0),
                    'col': payload.get('col', 0),
                    'timestamp': payload.get('timestamp'),
                }
            }
            if anomaly:
                message['data']['anomaly'] = anomaly
                message['data']['anomaly_id'] = anomaly_id

            async_to_sync(channel_layer.group_send)(
                f'room_{room_id}',
                message,
            )
        except Exception as e:
            print(f"[WebSocket] 广播失败: {e}")

    def start(self):
        try:
            self.client.connect(
                settings.MQTT_BROKER,
                settings.MQTT_PORT,
                keepalive=60,
            )
            print("[MQTT] 数据接收服务已启动...")
            self.client.loop_start()
        except Exception as e:
            print(f"[MQTT] 启动失败: {e}")

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()
        print("[MQTT] 数据接收服务已停止")


mqtt_service = MQTTDataIngestionService()
