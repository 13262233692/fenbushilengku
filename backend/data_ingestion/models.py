from django.db import models

class ColdRoom(models.Model):
    room_id = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=100)
    rows = models.IntegerField(default=5)
    cols = models.IntegerField(default=8)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.room_id})"

class SensorData(models.Model):
    room = models.ForeignKey(ColdRoom, on_delete=models.CASCADE, related_name='sensor_data')
    sensor_id = models.CharField(max_length=50)
    temperature = models.FloatField()
    humidity = models.FloatField()
    row_position = models.IntegerField()
    col_position = models.IntegerField()
    timestamp = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['room', 'timestamp']),
            models.Index(fields=['sensor_id', 'timestamp']),
        ]

    def __str__(self):
        return f"{self.sensor_id}: {self.temperature}°C @ {self.timestamp}"

class TemperatureAnomaly(models.Model):
    ANOMALY_TYPES = (
        ('SPIKE', '温度突变'),
        ('GRADUAL', '渐变异常'),
        ('THRESHOLD', '阈值超限'),
    )

    room = models.ForeignKey(ColdRoom, on_delete=models.CASCADE, related_name='anomalies')
    sensor_id = models.CharField(max_length=50)
    anomaly_type = models.CharField(max_length=20, choices=ANOMALY_TYPES)
    previous_temp = models.FloatField()
    current_temp = models.FloatField()
    temp_change = models.FloatField()
    threshold = models.FloatField()
    window_size = models.IntegerField()
    timestamp = models.DateTimeField(db_index=True)
    resolved = models.BooleanField(default=False)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['room', 'timestamp', 'resolved']),
        ]

    def __str__(self):
        return f"{self.anomaly_type} - {self.sensor_id}: {self.temp_change}°C"


class EdgeGateway(models.Model):
    room = models.OneToOneField(ColdRoom, on_delete=models.CASCADE, related_name='gateway')
    gateway_id = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=100)
    endpoint_url = models.URLField(max_length=500)
    api_key = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)
    last_heartbeat = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.gateway_id)"


class PIDController(models.Model):
    CONTROLLER_TYPES = (
        ('COMPRESSOR', '压缩机控制'),
        ('FAN', '风机控制'),
        ('DEFROST', '除霜控制'),
    )

    gateway = models.ForeignKey(EdgeGateway, on_delete=models.CASCADE, related_name='pid_controllers')
    controller_id = models.CharField(max_length=50)
    controller_type = models.CharField(max_length=20, choices=CONTROLLER_TYPES)
    kp = models.FloatField(verbose_name='比例系数 Kp')
    ki = models.FloatField(verbose_name='积分系数 Ki')
    kd = models.FloatField(verbose_name='微分系数 Kd')
    setpoint = models.FloatField(verbose_name='设定值')
    min_output = models.FloatField(default=0.0)
    max_output = models.FloatField(default=100.0)
    is_autotune_enabled = models.BooleanField(default=True)
    last_tuned_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['gateway', 'controller_id']

    def __str__(self):
        return f"{self.controller_type} - {self.controller_id} (Kp={self.kp}, Ki={self.ki}, Kd={self.kd}"


class PIDTuningLog(models.Model):
    TUNING_REASONS = (
        ('ANOMALY', '异常触发'),
        ('SCHEDULED', '定时调优'),
        ('MANUAL', '手动触发'),
        ('DRIFT', '参数漂移'),
    )

    controller = models.ForeignKey(PIDController, on_delete=models.CASCADE, related_name='tuning_logs')
    anomaly = models.ForeignKey(TemperatureAnomaly, on_delete=models.SET_NULL, null=True, blank=True)
    old_kp = models.FloatField()
    old_ki = models.FloatField()
    old_kd = models.FloatField()
    new_kp = models.FloatField()
    new_ki = models.FloatField()
    new_kd = models.FloatField()
    tuning_reason = models.CharField(max_length=20, choices=TUNING_REASONS)
    temperature_error = models.FloatField(verbose_name='温度误差')
    response_time = models.FloatField(verbose_name='响应时间', null=True, blank=True)
    overshoot = models.FloatField(verbose_name='超调量', null=True, blank=True)
    gateway_response = models.JSONField(null=True, blank=True)
    success = models.BooleanField(default=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.controller}: {self.old_kp}/{self.old_ki}/{self.old_kd} -> {self.new_kp}/{self.new_ki}/{self.new_kd}"
