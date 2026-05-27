import numpy as np
from collections import deque
from datetime import datetime, timedelta


class PIDAutoTuner:
    def __init__(self, history_size=100):
        self.history_size = history_size
        self.temperature_history = {}
        self.output_history = {}

    def _get_sensor_history(self, sensor_id):
        if sensor_id not in self.temperature_history:
            self.temperature_history[sensor_id] = {
                'timestamps': deque(maxlen=self.history_size),
                'temperatures': deque(maxlen=self.history_size),
                'setpoint': -18.0,
            }
        return self.temperature_history[sensor_id]

    def add_temperature_reading(self, sensor_id, temperature, timestamp, setpoint=None):
        history = self._get_sensor_history(sensor_id)
        if setpoint is not None:
            history['setpoint'] = setpoint

        history['timestamps'].append(timestamp)
        history['temperatures'].append(temperature)

    def calculate_system_response(self, sensor_id):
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

        temp_derivatives = np.gradient(temps, avg_sample_time)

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
            recent_std = np.std(recent_temps)
            steady_state_error = history['setpoint'] - recent_mean

            if recent_std > 0.01 and avg_sample_time > 0:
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
        sample_time = system_response['sample_time']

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

        new_kp = current_kp
        new_ki = current_ki
        new_kd = current_kd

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

        new_kp = current_kp * kp_factor
        new_ki = current_ki * ki_factor
        new_kd = current_kd * kd_factor

        new_kp = max(0.1, min(10.0, new_kp))
        new_ki = max(0.01, min(5.0, new_ki))
        new_kd = max(0.0, min(2.0, new_kd))

        new_kp = round(new_kp, 4)
        new_ki = round(new_ki, 4)
        new_kd = round(new_kd, 4)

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

    def analyze_anomaly_and_tune(self, anomaly, controller, sensor_id):
        self.add_temperature_reading(
            sensor_id,
            anomaly.current_temp,
            anomaly.timestamp,
            controller.setpoint,
        )

        system_response = self.calculate_system_response(sensor_id)

        pid_params = self.compute_pid_parameters(
            sensor_id,
            controller.kp,
            controller.ki,
            controller.kd,
            system_response,
            controller.controller_type,
        )

        return {
            'pid_params': pid_params,
            'system_response': system_response,
            'anomaly_type': anomaly.anomaly_type,
            'temp_change': anomaly.temp_change,
        }

    def clear_sensor_history(self, sensor_id):
        if sensor_id in self.temperature_history:
            del self.temperature_history[sensor_id]


auto_tuner = PIDAutoTuner()
