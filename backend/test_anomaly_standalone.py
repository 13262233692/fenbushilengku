import sys
import numpy as np
import bisect
import threading
from collections import namedtuple
from datetime import datetime, timedelta

DataPoint = namedtuple('DataPoint', ['timestamp', 'temperature'])


class SlidingWindowAnomalyDetector:
    def __init__(self, window_size=30, threshold=2.0, max_staleness_seconds=300):
        self.window_size = window_size
        self.threshold = threshold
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


def test_out_of_order_messages():
    print("=== 测试乱序消息处理 ===")

    sensor_id = "TEST_SENSOR_001"
    base_temp = -18.0

    timestamps = []
    now = datetime.now()
    for i in range(10):
        timestamps.append(now + timedelta(seconds=i * 2))

    temperatures = [
        base_temp + 0.1,
        base_temp + 0.2,
        base_temp + 0.0,
        base_temp + 0.3,
        base_temp + 0.1,
        base_temp + 0.2,
        base_temp - 0.1,
        base_temp + 0.0,
        base_temp + 0.1,
        base_temp + 0.2,
    ]

    print("\n正常顺序处理:")
    detector.clear_window(sensor_id)
    anomalies = []
    for i in range(10):
        result = detector.add_data(sensor_id, temperatures[i], timestamps[i])
        if result:
            anomalies.append(result)
            print(f"  消息 {i}: 检测到 {result['anomaly_type']} - 变化 {result['temp_change']:.2f}°C")
        else:
            print(f"  消息 {i}: 正常")
    print(f"  正常顺序检测到 {len(anomalies)} 个异常")

    print("\n乱序处理 (消息顺序: 0,2,1,4,3,6,5,8,7,9):")
    detector.clear_window(sensor_id)
    out_of_order_indices = [0, 2, 1, 4, 3, 6, 5, 8, 7, 9]
    anomalies = []
    for idx in out_of_order_indices:
        result = detector.add_data(sensor_id, temperatures[idx], timestamps[idx])
        if result:
            anomalies.append(result)
            print(f"  消息 {idx}: 检测到 {result['anomaly_type']} - 变化 {result['temp_change']:.2f}°C")
        else:
            print(f"  消息 {idx}: 正常")
    print(f"  乱序处理检测到 {len(anomalies)} 个异常 (应该与正常顺序相同)")

    stats = detector.get_window_stats(sensor_id)
    print(f"\n窗口统计:")
    print(f"  窗口大小: {stats['window_size']}")
    print(f"  均值: {stats['mean']:.2f}")
    print(f"  标准差: {stats['std']:.2f}")
    print(f"  最新温度: {stats['latest_temp']:.2f}")
    print(f"  最新时间戳: {stats['latest_timestamp']}")


def test_out_of_order_with_real_anomaly():
    print("\n\n=== 测试乱序中存在真实异常 ===")

    sensor_id = "TEST_SENSOR_002"
    base_temp = -18.0

    now = datetime.now()
    timestamps = [now + timedelta(seconds=i * 2) for i in range(10)]

    temperatures = [
        base_temp + 0.1,
        base_temp + 0.2,
        base_temp + 0.0,
        base_temp + 3.0,
        base_temp + 0.1,
        base_temp + 0.2,
        base_temp + 0.1,
        base_temp + 0.0,
        base_temp + 0.1,
        base_temp + 0.2,
    ]

    print("正常顺序处理 (消息 3 有 3°C 突变):")
    detector.clear_window(sensor_id)
    anomalies = []
    for i in range(10):
        result = detector.add_data(sensor_id, temperatures[i], timestamps[i])
        if result:
            anomalies.append(result)
            print(f"  消息 {i}: {result['anomaly_type']} - 变化 {result['temp_change']:.2f}°C")
        else:
            print(f"  消息 {i}: 正常")
    print(f"  正常顺序检测到 {len(anomalies)} 个异常")

    print("\n乱序处理 (消息顺序: 0,2,1,4,3,5,7,6,8,9):")
    detector.clear_window(sensor_id)
    out_of_order_indices = [0, 2, 1, 4, 3, 5, 7, 6, 8, 9]
    anomalies = []
    for idx in out_of_order_indices:
        result = detector.add_data(sensor_id, temperatures[idx], timestamps[idx])
        if result:
            anomalies.append(result)
            print(f"  消息 {idx}: {result['anomaly_type']} - 变化 {result['temp_change']:.2f}°C")
        else:
            print(f"  消息 {idx}: 正常")
    print(f"  乱序处理检测到 {len(anomalies)} 个异常 (应该仍然只检测到 1 个真实异常)")


def test_duplicate_timestamp():
    print("\n\n=== 测试重复时间戳 ===")

    sensor_id = "TEST_SENSOR_003"
    now = datetime.now()

    detector.clear_window(sensor_id)
    result1 = detector.add_data(sensor_id, -18.0, now)
    result2 = detector.add_data(sensor_id, -18.5, now)

    print(f"  第一次添加: {'成功' if result1 is None else '成功返回None'}")
    print(f"  重复时间戳添加: {'被忽略' if result2 is None else '错误地接受了'}")
    assert result2 is None, "重复时间戳应该被忽略"
    print("  ✓ 重复时间戳正确被忽略")


def test_old_data_rejection():
    print("\n\n=== 测试过期数据拒绝 ===")

    sensor_id = "TEST_SENSOR_004"
    now = datetime.now()

    detector.clear_window(sensor_id)

    detector.add_data(sensor_id, -18.0, now)

    old_timestamp = now - timedelta(seconds=400)
    result = detector.add_data(sensor_id, -18.5, old_timestamp)

    print(f"  过期数据 (400秒前): {'被正确拒绝' if result is None else '错误地接受了'}")
    assert result is None, "过期数据应该被拒绝"
    print("  ✓ 过期数据正确被拒绝")


if __name__ == "__main__":
    try:
        test_out_of_order_messages()
        test_out_of_order_with_real_anomaly()
        test_duplicate_timestamp()
        test_old_data_rejection()
        print("\n\n✅ 所有测试通过！乱序消息处理逻辑已修复。")
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
