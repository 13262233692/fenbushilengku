from celery import shared_task
from data_ingestion.mqtt_service import mqtt_service
from data_ingestion.models import TemperatureAnomaly
from data_ingestion.auto_tuning_service import auto_tuning_service


@shared_task
def start_mqtt_ingestion():
    mqtt_service.start()


@shared_task
def stop_mqtt_ingestion():
    mqtt_service.stop()


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def process_anomaly_autotune(self, anomaly_id):
    try:
        anomaly = TemperatureAnomaly.objects.get(id=anomaly_id)
        result = auto_tuning_service.process_anomaly(anomaly)

        if result is None:
            return {'status': 'skipped', 'reason': 'tuning not required'}

        return {
            'status': 'completed' if result['success'] else 'failed',
            'controller': result['controller'],
            'old_params': result['old_params'],
            'new_params': result['new_params'],
            'gateway_success': result['success'],
        }
    except TemperatureAnomaly.DoesNotExist:
        return {'status': 'error', 'reason': f'Anomaly {anomaly_id} not found'}
    except Exception as e:
        try:
            self.retry(exc=e)
        except self.MaxRetriesExceededError:
            return {'status': 'error', 'reason': str(e)}
