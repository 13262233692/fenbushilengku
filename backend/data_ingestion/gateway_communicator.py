import requests
import json
from datetime import datetime
from django.conf import settings


class GatewayCommunicator:
    def __init__(self, timeout=10, max_retries=3):
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()

    def _get_headers(self, api_key=None):
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'User-Agent': 'ColdStorage-AutoTuner/1.0',
        }
        if api_key:
            headers['Authorization'] = f'Bearer {api_key}'
            headers['X-API-Key'] = api_key
        return headers

    def send_pid_parameters(self, gateway, controller, new_kp, new_ki, new_kd,
                             tuning_reason='ANOMALY', anomaly_data=None):
        endpoint = f"{gateway.endpoint_url.rstrip('/')}/api/pid/update"

        payload = {
            'gateway_id': gateway.gateway_id,
            'timestamp': datetime.now().isoformat(),
            'controller': {
                'id': controller.controller_id,
                'type': controller.controller_type,
                'setpoint': controller.setpoint,
            },
            'pid_parameters': {
                'kp': new_kp,
                'ki': new_ki,
                'kd': new_kd,
                'min_output': controller.min_output,
                'max_output': controller.max_output,
            },
            'tuning_info': {
                'reason': tuning_reason,
                'source': 'AUTOTUNER',
                'old_parameters': {
                    'kp': controller.kp,
                    'ki': controller.ki,
                    'kd': controller.kd,
                },
            },
        }

        if anomaly_data:
            payload['tuning_info']['anomaly'] = {
                'type': anomaly_data.get('anomaly_type'),
                'temp_change': anomaly_data.get('temp_change'),
                'current_temp': anomaly_data.get('current_temp'),
            }

        return self._send_request(endpoint, payload, gateway.api_key)

    def get_gateway_status(self, gateway):
        endpoint = f"{gateway.endpoint_url.rstrip('/')}/api/status"

        return self._send_request(endpoint, {}, gateway.api_key, method='GET')

    def get_controller_status(self, gateway, controller):
        endpoint = f"{gateway.endpoint_url.rstrip('/')}/api/controller/{controller.controller_id}"

        return self._send_request(endpoint, {}, gateway.api_key, method='GET')

    def send_heartbeat_ack(self, gateway):
        endpoint = f"{gateway.endpoint_url.rstrip('/')}/api/heartbeat"
        payload = {
            'gateway_id': gateway.gateway_id,
            'timestamp': datetime.now().isoformat(),
            'status': 'ALIVE',
        }

        return self._send_request(endpoint, payload, gateway.api_key)

    def _send_request(self, endpoint, payload, api_key=None, method='POST'):
        headers = self._get_headers(api_key)

        for attempt in range(1, self.max_retries + 1):
            try:
                if method == 'GET':
                    response = self.session.get(
                        endpoint,
                        headers=headers,
                        timeout=self.timeout,
                    )
                else:
                    response = self.session.post(
                        endpoint,
                        json=payload,
                        headers=headers,
                        timeout=self.timeout,
                    )

                result = {
                    'success': response.status_code == 200,
                    'status_code': response.status_code,
                    'attempt': attempt,
                    'endpoint': endpoint,
                    'timestamp': datetime.now().isoformat(),
                }

                try:
                    result['response_data'] = response.json()
                except json.JSONDecodeError:
                    result['response_data'] = {'raw': response.text}

                if response.status_code == 200:
                    return result
                else:
                    result['error'] = f"HTTP {response.status_code}: {response.text[:500]}"

            except requests.exceptions.Timeout:
                result = {
                    'success': False,
                    'error': f'Request timed out after {self.timeout}s',
                    'attempt': attempt,
                    'endpoint': endpoint,
                }
            except requests.exceptions.ConnectionError as e:
                result = {
                    'success': False,
                    'error': f'Connection error: {str(e)}',
                    'attempt': attempt,
                    'endpoint': endpoint,
                }
            except requests.exceptions.RequestException as e:
                result = {
                    'success': False,
                    'error': f'Request error: {str(e)}',
                    'attempt': attempt,
                    'endpoint': endpoint,
                }

            if attempt < self.max_retries:
                import time
                wait_time = 2 ** attempt
                time.sleep(wait_time)

        return result

    def send_batch_pid_update(self, gateway, controllers_params):
        endpoint = f"{gateway.endpoint_url.rstrip('/')}/api/pid/batch-update"

        payload = {
            'gateway_id': gateway.gateway_id,
            'timestamp': datetime.now().isoformat(),
            'controllers': controllers_params,
        }

        return self._send_request(endpoint, payload, gateway.api_key)


gateway_communicator = GatewayCommunicator()
