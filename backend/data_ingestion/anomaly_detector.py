import numpy as np
import bisect
import threading
from collections import namedtuple
from django.conf import settings

DataPoint = namedtuple('DataPoint', ['timestamp', 'temperature'])


class SlidingWindowAnomalyDetector:
    def __init__(self, window_size=None, threshold=None, max_staleness_seconds=300):
        self.window_size = window_size or settings.SLIDING_WINDOW_SIZE
        self.threshold = threshold or settings.TEMPERATURE_THRESHOLD
        self.max_staleness_seconds = max_staleness_seconds
        self.windows = {}
        self.locks = {}

    def _get_lock(self, sensor_id):
        if sensor_id not in self.locks:
            self.locks[sensor_id] = threading.Lock()
        return self.locks[sensor_id]

    def _get_window(self, sensor_id):
        if sensor_id not in self.windows:
            self.windows[sensor_id] = {
                'data': [],
                'mean': 0.0,
                'std': 0.0,
                'latest_timestamp': None,
            }
        return self.windows[sensor_id]

    def add_data(self, sensor_id, temperature, timestamp):
        lock = self._get_lock(sensor_id)
        with lock:
            window = self._get_window(sensor_id)

            if window['data']:
                time_diff = (timestamp - window['data'][-1].timestamp).total_seconds()
                if time_diff < -self.max_staleness_seconds:
                    return None

            new_point = DataPoint(timestamp=timestamp, temperature=temperature)

            timestamps = [dp.timestamp for dp in window['data']]
            insert_pos = bisect.bisect_left(timestamps, timestamp)

            if insert_pos < len(window['data']):
                existing = window['data'][insert_pos]
                if existing.timestamp == timestamp:
                    return None

            window['data'].insert(insert_pos, new_point)

            if len(window['data']) > self.window_size:
                window['data'] = window['data'][-self.window_size:]

            temps_list = [dp.temperature for dp in window['data']]
            if len(temps_list) >= 2:
                window['mean'] = np.mean(temps_list)
                window['std'] = np.std(temps_list)

            window['latest_timestamp'] = window['data'][-1].timestamp

            return self._detect_anomaly(sensor_id, temperature, timestamp, window)

    def _detect_anomaly(self, sensor_id, current_temp, current_timestamp, window):
        data = window['data']

        if len(data) < 5:
            return None

        current_idx = None
        for i, dp in enumerate(data):
            if dp.timestamp == current_timestamp:
                current_idx = i
                break

        if current_idx is None:
            return None

        previous_temp = data[current_idx - 1].temperature if current_idx > 0 else current_temp

        result = {
            'sensor_id': sensor_id,
            'current_temp': current_temp,
            'window_size': len(data),
            'threshold': self.threshold,
            'anomaly_type': None,
            'temp_change': 0.0,
            'previous_temp': previous_temp,
        }

        if current_idx > 0:
            recent_change = abs(current_temp - data[current_idx - 1].temperature)
            result['temp_change'] = recent_change

            if recent_change > self.threshold:
                result['anomaly_type'] = 'SPIKE'
                return result

        if window['std'] > 0:
            z_score = abs(current_temp - window['mean']) / window['std']
            if z_score > 3.0:
                result['anomaly_type'] = 'GRADUAL'
                result['temp_change'] = current_temp - window['mean']
                return result

        if current_temp > 5 or current_temp < -30:
            result['anomaly_type'] = 'THRESHOLD'
            return result

        return None

    def get_window_stats(self, sensor_id):
        lock = self._get_lock(sensor_id)
        with lock:
            window = self._get_window(sensor_id)
            return {
                'sensor_id': sensor_id,
                'window_size': len(window['data']),
                'mean': window['mean'],
                'std': window['std'],
                'latest_temp': window['data'][-1].temperature if window['data'] else None,
                'latest_timestamp': window['latest_timestamp'],
            }

    def clear_window(self, sensor_id):
        lock = self._get_lock(sensor_id)
        with lock:
            if sensor_id in self.windows:
                del self.windows[sensor_id]
            if sensor_id in self.locks:
                del self.locks[sensor_id]


detector = SlidingWindowAnomalyDetector()
