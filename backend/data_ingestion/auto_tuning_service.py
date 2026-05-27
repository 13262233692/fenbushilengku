import logging
from datetime import datetime
from django.utils import timezone

from data_ingestion.models import (
    EdgeGateway,
    PIDController,
    PIDTuningLog,
)
from data_ingestion.auto_tuner import auto_tuner
from data_ingestion.gateway_communicator import gateway_communicator

logger = logging.getLogger(__name__)


class AutoTuningService:
    def __init__(self):
        self.min_tuning_interval = 300
        self.controller_tuning_times = {}

    def process_anomaly(self, anomaly):
        try:
            if not self._should_tune(anomaly):
                logger.info(f"Skipping tuning for anomaly {anomaly.id}: tuning not required")
                return None

            gateway = self._get_gateway_for_room(anomaly.room)
            if not gateway:
                logger.warning(f"No gateway configured for room {anomaly.room.room_id}")
                return None

            if not gateway.is_active:
                logger.info(f"Gateway {gateway.gateway_id} is inactive")
                return None

            controller = self._get_appropriate_controller(gateway, anomaly)
            if not controller:
                logger.warning(f"No suitable controller found for anomaly {anomaly.id}")
                return None

            if not controller.is_autotune_enabled:
                logger.info(f"Auto-tuning disabled for controller {controller.controller_id}")
                return None

            tuning_result = self._compute_and_apply_tuning(
                anomaly, controller, gateway
            )

            return tuning_result

        except Exception as e:
            logger.error(f"Error processing anomaly {anomaly.id}: {str(e)}", exc_info=True)
            return None

    def _should_tune(self, anomaly):
        if anomaly.anomaly_type in ['SPIKE', 'GRADUAL', 'THRESHOLD']:
            return True
        return False

    def _get_gateway_for_room(self, room):
        try:
            return room.gateway
        except EdgeGateway.DoesNotExist:
            return None

    def _get_appropriate_controller(self, gateway, anomaly):
        if abs(anomaly.temp_change) > 3:
            return PIDController.objects.filter(
                gateway=gateway,
                controller_type='COMPRESSOR',
            ).first()

        if anomaly.anomaly_type == 'THRESHOLD':
            if anomaly.current_temp > 0:
                return PIDController.objects.filter(
                    gateway=gateway,
                    controller_type='COMPRESSOR',
                ).first()
            else:
                return PIDController.objects.filter(
                    gateway=gateway,
                    controller_type='FAN',
                ).first()

        return PIDController.objects.filter(
            gateway=gateway,
            controller_type='COMPRESSOR',
        ).first()

    def _compute_and_apply_tuning(self, anomaly, controller, gateway):
        sensor_id = anomaly.sensor_id

        auto_tuner.add_temperature_reading(
            sensor_id,
            anomaly.current_temp,
            anomaly.timestamp,
            controller.setpoint,
        )

        system_response = auto_tuner.calculate_system_response(sensor_id)

        pid_result = auto_tuner.compute_pid_parameters(
            sensor_id,
            controller.kp,
            controller.ki,
            controller.kd,
            system_response,
            controller.controller_type,
        )

        if not pid_result.get('needs_tuning'):
            logger.info(
                f"No tuning needed for controller {controller.controller_id}: "
                f"{pid_result.get('tuning_reason')}"
            )
            return None

        old_kp, old_ki, old_kd = controller.kp, controller.ki, controller.kd
        new_kp = pid_result['kp']
        new_ki = pid_result['ki']
        new_kd = pid_result['kd']

        gateway_response = gateway_communicator.send_pid_parameters(
            gateway=gateway,
            controller=controller,
            new_kp=new_kp,
            new_ki=new_ki,
            new_kd=new_kd,
            tuning_reason='ANOMALY',
            anomaly_data={
                'anomaly_type': anomaly.anomaly_type,
                'temp_change': anomaly.temp_change,
                'current_temp': anomaly.current_temp,
            },
        )

        success = gateway_response.get('success', False)

        if success:
            controller.kp = new_kp
            controller.ki = new_ki
            controller.kd = new_kd
            controller.last_tuned_at = timezone.now()
            controller.save()

            logger.info(
                f"Successfully tuned controller {controller.controller_id}: "
                f"Kp: {old_kp} -> {new_kp}, "
                f"Ki: {old_ki} -> {new_ki}, "
                f"Kd: {old_kd} -> {new_kd}"
            )

        tuning_log = PIDTuningLog.objects.create(
            controller=controller,
            anomaly=anomaly,
            old_kp=old_kp,
            old_ki=old_ki,
            old_kd=old_kd,
            new_kp=new_kp,
            new_ki=new_ki,
            new_kd=new_kd,
            tuning_reason='ANOMALY',
            temperature_error=pid_result.get('system_analysis', {}).get('error', 0),
            response_time=system_response.get('response_time') if system_response else None,
            overshoot=system_response.get('overshoot') if system_response else None,
            gateway_response=gateway_response,
            success=success,
            error_message='' if success else gateway_response.get('error', 'Unknown error'),
        )

        return {
            'success': success,
            'controller': controller.controller_id,
            'old_params': {'kp': old_kp, 'ki': old_ki, 'kd': old_kd},
            'new_params': {'kp': new_kp, 'ki': new_ki, 'kd': new_kd},
            'gateway_response': gateway_response,
            'tuning_log_id': tuning_log.id,
        }

    def manual_tune(self, controller, new_kp, new_ki, new_kd, reason='MANUAL'):
        old_kp, old_ki, old_kd = controller.kp, controller.ki, controller.kd

        gateway = controller.gateway

        gateway_response = gateway_communicator.send_pid_parameters(
            gateway=gateway,
            controller=controller,
            new_kp=new_kp,
            new_ki=new_ki,
            new_kd=new_kd,
            tuning_reason=reason,
        )

        success = gateway_response.get('success', False)

        if success:
            controller.kp = new_kp
            controller.ki = new_ki
            controller.kd = new_kd
            controller.last_tuned_at = timezone.now()
            controller.save()

        tuning_log = PIDTuningLog.objects.create(
            controller=controller,
            old_kp=old_kp,
            old_ki=old_ki,
            old_kd=old_kd,
            new_kp=new_kp,
            new_ki=new_ki,
            new_kd=new_kd,
            tuning_reason=reason,
            temperature_error=0,
            gateway_response=gateway_response,
            success=success,
            error_message='' if success else gateway_response.get('error', 'Unknown error'),
        )

        return {
            'success': success,
            'old_params': {'kp': old_kp, 'ki': old_ki, 'kd': old_kd},
            'new_params': {'kp': new_kp, 'ki': new_ki, 'kd': new_kd},
            'gateway_response': gateway_response,
            'tuning_log_id': tuning_log.id,
        }


auto_tuning_service = AutoTuningService()
