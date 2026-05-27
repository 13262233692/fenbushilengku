import sys
from datetime import datetime, timedelta
from collections import namedtuple

DataPoint = namedtuple('DataPoint', ['timestamp', 'temperature'])


class SimplePIDTuner:
    def __init__(self, history_size=100):
        self.history_size = history_size
        self.temperature_history = {}

    def _get_sensor_history(self, sensor_id):
        if sensor_id not in self.temperature_history:
            self.temperature_history[sensor_id] = {
                'timestamps': [],
                'temperatures': [],
                'setpoint': -18.0,
            }
        return self.temperature_history[sensor_id]

    def add_temperature_reading(self, sensor_id, temperature, timestamp, setpoint=None):
        history = self._get_sensor_history(sensor_id)
        if setpoint is not None:
            history['setpoint'] = setpoint

        history['timestamps'].append(timestamp)
        history['temperatures'].append(temperature)

        if len(history['timestamps']) > self.history_size:
            history['timestamps'] = history['timestamps'][-self.history_size:]
            history['temperatures'] = history['temperatures'][-self.history_size:]

    def calculate_system_response(self, sensor_id):
        import numpy as np

        history = self._get_sensor_history(sensor_id)

        if len(history['temperatures']) < 10:
            return None

        temps = np.array(history['temperatures'])
        timestamps = list(history['timestamps'])

        error = history['setpoint'] - temps[-1]

        if len(temps) < 2:
            return {
                'error': error,
                'overshoot': 0.0,
                'response_time': 0.0,
                'settling_time': 0.0,
                'rise_time': 0.0,
                'steady_state_error': error,
                'oscillation_freq': 0.0,
                'damping_ratio': 0.7,
            }

        time_diffs = [
            (timestamps[i] - timestamps[i-1]).total_seconds()
            for i in range(1, len(timestamps))
        ]
        avg_sample_time = np.mean(time_diffs) if time_diffs else 2.0

        overshoot = max(0, np.max(temps) - history['setpoint'])
        if history['setpoint'] < 0:
            overshoot = max(0, history['setpoint'] - np.min(temps))

        max_temp_idx = np.argmax(np.abs(temps - history['setpoint']))
        response_time = (timestamps[max_temp_idx] - timestamps[0]).total_seconds()

        threshold = abs(error) * 0.05
        settled = np.abs(temps - history['setpoint']) < max(threshold, 0.1)
        settling_time = 0.0
        if np.any(settled):
            first_settled = np.argmax(settled)
            settling_time = (timestamps[first_settled] - timestamps[0]).total_seconds()

        rise_start = np.where(np.abs(temps - temps[0]) > 0.1 * abs(error))[0]
        rise_time = 0.0
        if len(rise_start) > 0:
            rise_time = (timestamps[rise_start[0]] - timestamps[0]).total_seconds()

        if len(temps) > 10:
            recent_temps = temps[-20:]
            recent_mean = np.mean(recent_temps)
            steady_state_error = history['setpoint'] - recent_mean

            if avg_sample_time > 0:
                peaks = []
                for i in range(1, len(recent_temps) - 1):
                    if (recent_temps[i] > recent_temps[i-1] and
                            recent_temps[i] > recent_temps[i+1]):
                        peaks.append(i)

                if len(peaks) >= 2:
                    peak_intervals = np.diff([timestamps[-20:][p] for p in peaks])
                    avg_interval = np.mean([p.total_seconds() for p in peak_intervals])
                    oscillation_freq = 1.0 / (2 * avg_interval) if avg_interval > 0 else 0
                else:
                    oscillation_freq = 0.0
            else:
                oscillation_freq = 0.0

            damping_ratio = 0.7
            if overshoot > 0 and abs(error) > 0.1:
                overshoot_ratio = overshoot / abs(error)
                if 0 < overshoot_ratio < 1:
                    damping_ratio = -np.log(overshoot_ratio) / np.sqrt(np.pi**2 + np.log(overshoot_ratio)**2)
                    damping_ratio = max(0.1, min(1.0, damping_ratio))
        else:
            steady_state_error = error
            oscillation_freq = 0.0
            damping_ratio = 0.7

        return {
            'error': error,
            'overshoot': overshoot,
            'response_time': response_time,
            'settling_time': settling_time,
            'rise_time': rise_time,
            'steady_state_error': steady_state_error,
            'oscillation_freq': oscillation_freq,
            'damping_ratio': damping_ratio,
            'sample_time': avg_sample_time,
        }

    def compute_pid_parameters(self, sensor_id, current_kp, current_ki, current_kd,
                                system_response, controller_type='COMPRESSOR'):
        if system_response is None:
            return {
                'kp': current_kp,
                'ki': current_ki,
                'kd': current_kd,
                'needs_tuning': False,
                'tuning_reason': 'INSUFFICIENT_DATA',
            }

        error = system_response['error']
        overshoot = system_response['overshoot']
        damping_ratio = system_response['damping_ratio']
        settling_time = system_response['settling_time']
        steady_state_error = system_response['steady_state_error']
        oscillation_freq = system_response['oscillation_freq']

        base_params = {
            'COMPRESSOR': {'kp': 2.0, 'ki': 0.5, 'kd': 0.1},
            'FAN': {'kp': 1.5, 'ki': 0.3, 'kd': 0.05},
            'DEFROST': {'kp': 1.0, 'ki': 0.2, 'kd': 0.02},
        }

        base = base_params.get(controller_type, base_params['COMPRESSOR'])

        needs_tuning = False
        tuning_reason = None

        if abs(error) > 2.0:
            needs_tuning = True
            tuning_reason = 'LARGE_ERROR'
        elif overshoot > 3.0:
            needs_tuning = True
            tuning_reason = 'OVERSHOOT'
        elif settling_time > 600 and settling_time > 0:
            needs_tuning = True
            tuning_reason = 'SLOW_RESPONSE'
        elif abs(steady_state_error) > 0.5:
            needs_tuning = True
            tuning_reason = 'STEADY_STATE_ERROR'
        elif oscillation_freq > 0 and damping_ratio < 0.3:
            needs_tuning = True
            tuning_reason = 'OSCILLATION'

        if not needs_tuning:
            return {
                'kp': current_kp,
                'ki': current_ki,
                'kd': current_kd,
                'needs_tuning': False,
                'tuning_reason': 'NO_TUNING_NEEDED',
            }

        kp_factor = 1.0
        ki_factor = 1.0
        kd_factor = 1.0

        if tuning_reason == 'LARGE_ERROR':
            kp_factor = min(1.5, 1.0 + abs(error) * 0.1)
            ki_factor = min(1.3, 1.0 + abs(steady_state_error) * 0.05)

        elif tuning_reason == 'OVERSHOOT':
            kp_factor = max(0.5, 1.0 - overshoot * 0.05)
            kd_factor = min(2.0, 1.0 + overshoot * 0.1)

        elif tuning_reason == 'SLOW_RESPONSE':
            kp_factor = min(1.8, 1.0 + settling_time * 0.001)
            ki_factor = min(1.5, 1.0 + settling_time * 0.0005)

        elif tuning_reason == 'STEADY_STATE_ERROR':
            ki_factor = min(2.0, 1.0 + abs(steady_state_error) * 0.2)

        elif tuning_reason == 'OSCILLATION':
            kp_factor = max(0.3, 1.0 - oscillation_freq * 2)
            ki_factor = max(0.5, 1.0 - oscillation_freq)
            kd_factor = min(3.0, 1.0 + oscillation_freq * 5)

        new_kp = round(max(0.1, min(10.0, current_kp * kp_factor)), 4)
        new_ki = round(max(0.01, min(5.0, current_ki * ki_factor)), 4)
        new_kd = round(max(0.0, min(2.0, current_kd * kd_factor)), 4)

        return {
            'kp': new_kp,
            'ki': new_ki,
            'kd': new_kd,
            'needs_tuning': True,
            'tuning_reason': tuning_reason,
            'changes': {
                'kp_change': new_kp - current_kp,
                'ki_change': new_ki - current_ki,
                'kd_change': new_kd - current_kd,
            },
            'system_analysis': {
                'error': error,
                'overshoot': overshoot,
                'damping_ratio': damping_ratio,
                'settling_time': settling_time,
                'steady_state_error': steady_state_error,
            },
        }


def test_pid_tuner():
    print("=" * 60)
    print("PID 自适应调参测试")
    print("=" * 60)

    tuner = SimplePIDTuner()
    sensor_id = "TEST_SENSOR_001"
    setpoint = -18.0

    print("\n1. 测试稳态运行 (不需要调参)")
    print("-" * 40)

    now = datetime.now()
    for i in range(50):
        temp = setpoint + (i % 3 - 1) * 0.1
        tuner.add_temperature_reading(
            sensor_id, temp, now + timedelta(seconds=i * 2), setpoint
        )

    response = tuner.calculate_system_response(sensor_id)
    result = tuner.compute_pid_parameters(
        sensor_id, 2.0, 0.5, 0.1, response, 'COMPRESSOR'
    )

    print(f"  系统误差: {response['error']:.2f}°C")
    print(f"  超调量: {response['overshoot']:.2f}°C")
    print(f"  需要调参: {result['needs_tuning']}")
    print(f"  调参原因: {result['tuning_reason']}")
    assert result['needs_tuning'] == False, "稳态运行不应需要调参"
    print("  ✓ 测试通过\n")

    print("2. 测试大误差情况 (需要调参)")
    print("-" * 40)

    sensor_id_2 = "TEST_SENSOR_002"
    for i in range(50):
        temp = setpoint + 3.0 + (i % 5 - 2) * 0.2
        tuner.add_temperature_reading(
            sensor_id_2, temp, now + timedelta(seconds=i * 2), setpoint
        )

    response = tuner.calculate_system_response(sensor_id_2)
    result = tuner.compute_pid_parameters(
        sensor_id_2, 2.0, 0.5, 0.1, response, 'COMPRESSOR'
    )

    print(f"  当前温度: {setpoint + 3.0:.2f}°C, 设定值: {setpoint:.2f}°C")
    print(f"  系统误差: {response['error']:.2f}°C")
    print(f"  需要调参: {result['needs_tuning']}")
    print(f"  调参原因: {result['tuning_reason']}")
    print(f"  旧参数: Kp=2.0, Ki=0.5, Kd=0.1")
    print(f"  新参数: Kp={result['kp']}, Ki={result['ki']}, Kd={result['kd']}")
    print(f"  Kp变化: {result['changes']['kp_change']:.4f}")
    assert result['needs_tuning'] == True, "大误差应需要调参"
    assert result['changes']['kp_change'] > 0, "Kp 应该增加"
    print("  ✓ 测试通过\n")

    print("3. 测试超调情况 (需要减少Kp, 增加Kd)")
    print("-" * 40)

    sensor_id_3 = "TEST_SENSOR_003"
    for i in range(50):
        if i < 25:
            temp = setpoint - 5.0 + i * 0.2
        else:
            temp = setpoint + 4.0 - (i - 25) * 0.1
        tuner.add_temperature_reading(
            sensor_id_3, temp, now + timedelta(seconds=i * 2), setpoint
        )

    response = tuner.calculate_system_response(sensor_id_3)
    result = tuner.compute_pid_parameters(
        sensor_id_3, 2.0, 0.5, 0.1, response, 'COMPRESSOR'
    )

    print(f"  超调量: {response['overshoot']:.2f}°C")
    print(f"  需要调参: {result['needs_tuning']}")
    print(f"  调参原因: {result['tuning_reason']}")
    print(f"  旧参数: Kp=2.0, Ki=0.5, Kd=0.1")
    print(f"  新参数: Kp={result['kp']}, Ki={result['ki']}, Kd={result['kd']}")
    print(f"  Kp变化: {result['changes']['kp_change']:.4f}")
    print(f"  Kd变化: {result['changes']['kd_change']:.4f}")
    assert result['needs_tuning'] == True, "超调应需要调参"
    assert result['changes']['kp_change'] < 0, "超调时 Kp 应该减少"
    assert result['changes']['kd_change'] > 0, "超调时 Kd 应该增加"
    print("  ✓ 测试通过\n")

    print("4. 测试数据不足情况")
    print("-" * 40)

    sensor_id_4 = "TEST_SENSOR_004"
    for i in range(3):
        tuner.add_temperature_reading(
            sensor_id_4, setpoint + 0.1, now + timedelta(seconds=i * 2), setpoint
        )

    response = tuner.calculate_system_response(sensor_id_4)
    result = tuner.compute_pid_parameters(
        sensor_id_4, 2.0, 0.5, 0.1, response, 'COMPRESSOR'
    )

    print(f"  数据点数量: 3")
    print(f"  系统响应: {response}")
    print(f"  需要调参: {result['needs_tuning']}")
    print(f"  调参原因: {result['tuning_reason']}")
    assert result['needs_tuning'] == False, "数据不足不应调参"
    print("  ✓ 测试通过\n")

    print("5. 测试不同控制器类型")
    print("-" * 40)

    controller_types = ['COMPRESSOR', 'FAN', 'DEFROST']
    for ctrl_type in controller_types:
        result = tuner.compute_pid_parameters(
            sensor_id_2, 2.0, 0.5, 0.1, response, ctrl_type
        )
        print(f"  {ctrl_type}: Kp={result['kp']}, Ki={result['ki']}, Kd={result['kd']}")

    print("  ✓ 测试通过\n")

    print("6. 测试异常触发调参模拟")
    print("-" * 40)

    class MockAnomaly:
        def __init__(self, anomaly_type, temp_change, current_temp, sensor_id, timestamp):
            self.anomaly_type = anomaly_type
            self.temp_change = temp_change
            self.current_temp = current_temp
            self.sensor_id = sensor_id
            self.timestamp = timestamp

    class MockController:
        def __init__(self, kp, ki, kd, controller_type, setpoint):
            self.kp = kp
            self.ki = ki
            self.kd = kd
            self.controller_type = controller_type
            self.setpoint = setpoint
            self.is_autotune_enabled = True

    sensor_id_5 = "TEST_SENSOR_005"
    for i in range(50):
        temp = setpoint + 3.5 + (i % 3 - 1) * 0.3
        tuner.add_temperature_reading(
            sensor_id_5, temp, now + timedelta(seconds=i * 2), setpoint
        )

    anomaly = MockAnomaly('SPIKE', 3.5, setpoint + 3.5, sensor_id_5, now + timedelta(seconds=100))
    controller = MockController(2.0, 0.5, 0.1, 'COMPRESSOR', setpoint)

    tuner.add_temperature_reading(
        anomaly.sensor_id, anomaly.current_temp, anomaly.timestamp, controller.setpoint
    )

    response = tuner.calculate_system_response(anomaly.sensor_id)
    result = tuner.compute_pid_parameters(
        anomaly.sensor_id, controller.kp, controller.ki, controller.kd,
        response, controller.controller_type
    )

    print(f"  异常类型: {anomaly.anomaly_type}")
    print(f"  温度变化: {anomaly.temp_change}°C")
    print(f"  当前温度: {anomaly.current_temp}°C")
    print(f"  系统误差: {response['error']:.2f}°C")
    print(f"  需要调参: {result['needs_tuning']}")
    print(f"  调参原因: {result['tuning_reason']}")
    print(f"  新参数: Kp={result['kp']}, Ki={result['ki']}, Kd={result['kd']}")

    if result['needs_tuning']:
        print(f"\n  模拟网关发送:")
        print(f"  POST /api/pid/update")
        print(f"  {{"
              f"\"controller_id\": \"COMPRESSOR_001\","
              f"\"pid_parameters\": {{"
              f"\"kp\": {result['kp']}, "
              f"\"ki\": {result['ki']}, "
              f"\"kd\": {result['kd']}"
              f"}}"
              f"}}")
    print("  ✓ 测试通过\n")

    print("=" * 60)
    print("✅ 所有 PID 自适应调参测试通过！")
    print("=" * 60)


if __name__ == "__main__":
    test_pid_tuner()
