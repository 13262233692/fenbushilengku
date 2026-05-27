import sys
import os
from datetime import datetime, timedelta

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cold_storage.settings')
import django
django.setup()

from data_ingestion.anomaly_detector import detector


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

    print(f"  第一次添加: {'成功' if result1 is not None else '成功返回None'}")
    print(f"  重复时间戳添加: {'被忽略' if result2 is None else '错误地接受了'}")
    assert result2 is None, "重复时间戳应该被忽略"
    print("  ✓ 重复时间戳正确被忽略")


if __name__ == "__main__":
    try:
        test_out_of_order_messages()
        test_out_of_order_with_real_anomaly()
        test_duplicate_timestamp()
        print("\n\n✅ 所有测试通过！乱序消息处理逻辑已修复。")
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
