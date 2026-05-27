from rest_framework import serializers
from data_ingestion.models import (
    ColdRoom,
    SensorData,
    TemperatureAnomaly,
    EdgeGateway,
    PIDController,
    PIDTuningLog,
)


class ColdRoomSerializer(serializers.ModelSerializer):
    class Meta:
        model = ColdRoom
        fields = ['id', 'room_id', 'name', 'rows', 'cols', 'created_at']


class SensorDataSerializer(serializers.ModelSerializer):
    class Meta:
        model = SensorData
        fields = [
            'id', 'room', 'sensor_id', 'temperature', 'humidity',
            'row_position', 'col_position', 'timestamp',
        ]


class TemperatureAnomalySerializer(serializers.ModelSerializer):
    class Meta:
        model = TemperatureAnomaly
        fields = [
            'id', 'room', 'sensor_id', 'anomaly_type',
            'previous_temp', 'current_temp', 'temp_change',
            'threshold', 'window_size', 'timestamp', 'resolved',
        ]


class EdgeGatewaySerializer(serializers.ModelSerializer):
    room_name = serializers.CharField(source='room.name', read_only=True)
    room_id = serializers.CharField(source='room.room_id', read_only=True)

    class Meta:
        model = EdgeGateway
        fields = [
            'id', 'gateway_id', 'name', 'room', 'room_id', 'room_name',
            'endpoint_url', 'is_active', 'last_heartbeat', 'created_at',
        ]
        read_only_fields = ['id', 'last_heartbeat', 'created_at']


class PIDControllerSerializer(serializers.ModelSerializer):
    gateway_name = serializers.CharField(source='gateway.name', read_only=True)
    gateway_id = serializers.CharField(source='gateway.gateway_id', read_only=True)

    class Meta:
        model = PIDController
        fields = [
            'id', 'controller_id', 'controller_type', 'gateway', 'gateway_id', 'gateway_name',
            'kp', 'ki', 'kd', 'setpoint', 'min_output', 'max_output',
            'is_autotune_enabled', 'last_tuned_at', 'created_at',
        ]
        read_only_fields = ['id', 'last_tuned_at', 'created_at']


class PIDTuningLogSerializer(serializers.ModelSerializer):
    controller_id = serializers.CharField(source='controller.controller_id', read_only=True)
    controller_type = serializers.CharField(source='controller.controller_type', read_only=True)
    anomaly_type = serializers.CharField(source='anomaly.anomaly_type', read_only=True, default=None)

    class Meta:
        model = PIDTuningLog
        fields = [
            'id', 'controller', 'controller_id', 'controller_type',
            'anomaly', 'anomaly_type',
            'old_kp', 'old_ki', 'old_kd',
            'new_kp', 'new_ki', 'new_kd',
            'tuning_reason', 'temperature_error',
            'response_time', 'overshoot',
            'gateway_response', 'success', 'error_message',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']


class ManualTuneSerializer(serializers.Serializer):
    kp = serializers.FloatField()
    ki = serializers.FloatField()
    kd = serializers.FloatField()
    reason = serializers.CharField(default='MANUAL')


class HeatmapDataSerializer(serializers.Serializer):
    room_id = serializers.CharField()
    sensor_id = serializers.CharField()
    temperature = serializers.FloatField()
    humidity = serializers.FloatField()
    row = serializers.IntegerField(source='row_position')
    col = serializers.IntegerField(source='col_position')
    timestamp = serializers.DateTimeField()


class RoomHeatmapSerializer(serializers.Serializer):
    room_id = serializers.CharField()
    room_name = serializers.CharField()
    rows = serializers.IntegerField()
    cols = serializers.IntegerField()
    grid = serializers.ListField()
    updated_at = serializers.DateTimeField()
