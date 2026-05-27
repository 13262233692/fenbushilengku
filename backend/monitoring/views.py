from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.decorators import action
from django.db.models import Q
from django.utils import timezone
from datetime import timedelta
from data_ingestion.models import (
    ColdRoom,
    SensorData,
    TemperatureAnomaly,
    EdgeGateway,
    PIDController,
    PIDTuningLog,
)
from data_ingestion.auto_tuning_service import auto_tuning_service
from data_ingestion.gateway_communicator import gateway_communicator
from .serializers import (
    ColdRoomSerializer,
    SensorDataSerializer,
    TemperatureAnomalySerializer,
    EdgeGatewaySerializer,
    PIDControllerSerializer,
    PIDTuningLogSerializer,
    ManualTuneSerializer,
    HeatmapDataSerializer,
    RoomHeatmapSerializer,
)


class ColdRoomViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ColdRoom.objects.all()
    serializer_class = ColdRoomSerializer

    @action(detail=True, methods=['get'])
    def heatmap(self, request, pk=None):
        room = self.get_object()
        latest_data = (
            SensorData.objects
            .filter(room=room)
            .order_by('sensor_id', '-timestamp')
            .distinct('sensor_id')
        )

        grid = [[None for _ in range(room.cols)]
        for data in latest_data:
            if 0 <= data.row_position < room.rows and 0 <= data.col_position < room.cols:
                grid[data.row_position][data.col_position] = {
                    'sensor_id': data.sensor_id,
                    'temperature': data.temperature,
                    'humidity': data.humidity,
                }

        serializer = RoomHeatmapSerializer({
            'room_id': room.room_id,
            'room_name': room.name,
            'rows': room.rows,
            'cols': room.cols,
            'grid': grid,
            'updated_at': latest_data[0].timestamp if latest_data else timezone.now(),
        })
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def anomalies(self, request, pk=None):
        room = self.get_object()
        hours = int(request.query_params.get('hours', 24))
        since = timezone.now() - timedelta(hours=hours)
        anomalies = TemperatureAnomaly.objects.filter(
            room=room,
            timestamp__gte=since,
        ).order_by('-timestamp')
        serializer = TemperatureAnomalySerializer(anomalies, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def gateway(self, request, pk=None):
        room = self.get_object()
        try:
            gateway = room.gateway
            serializer = EdgeGatewaySerializer(gateway)
            return Response(serializer.data)
        except EdgeGateway.DoesNotExist:
            return Response({'detail': '该冷库未配置边缘网关'}, status=404)


class EdgeGatewayViewSet(viewsets.ModelViewSet):
    queryset = EdgeGateway.objects.all()
    serializer_class = EdgeGatewaySerializer

    @action(detail=True, methods=['get'])
    def controllers(self, request, pk=None):
        gateway = self.get_object()
        controllers = PIDController.objects.filter(gateway=gateway)
        serializer = PIDControllerSerializer(controllers, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def status(self, request, pk=None):
        gateway = self.get_object()
        try:
            result = gateway_communicator.get_gateway_status(gateway)
            return Response(result)
        except Exception as e:
            return Response(
                {'success': False, 'error': str(e)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )

    @action(detail=True, methods=['post'])
    def test_connection(self, request, pk=None):
        gateway = self.get_object()
        try:
            result = gateway_communicator.get_gateway_status(gateway)
            if result.get('success'):
                gateway.last_heartbeat = timezone.now()
                gateway.save()
            return Response(result)
        except Exception as e:
            return Response(
                {'success': False, 'error': str(e)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )


class PIDControllerViewSet(viewsets.ModelViewSet):
    queryset = PIDController.objects.all()
    serializer_class = PIDControllerSerializer

    @action(detail=True, methods=['post'])
    def manual_tune(self, request, pk=None):
        controller = self.get_object()
        serializer = ManualTuneSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = auto_tuning_service.manual_tune(
            controller=controller,
            new_kp=serializer.validated_data['kp'],
            new_ki=serializer.validated_data['ki'],
            new_kd=serializer.validated_data['kd'],
            reason=serializer.validated_data.get('reason', 'MANUAL'),
        )

        return Response(result)

    @action(detail=True, methods=['get'])
    def tuning_history(self, request, pk=None):
        controller = self.get_object()
        limit = int(request.query_params.get('limit', 50))
        logs = PIDTuningLog.objects.filter(
            controller=controller
        ).order_by('-created_at')[:limit]
        serializer = PIDTuningLogSerializer(logs, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def controller_status(self, request, pk=None):
        controller = self.get_object()
        try:
            result = gateway_communicator.get_controller_status(controller.gateway, controller)
            return Response(result)
        except Exception as e:
            return Response(
                {'success': False, 'error': str(e)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )


class PIDTuningLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PIDTuningLog.objects.all()
    serializer_class = PIDTuningLogSerializer

    def get_queryset(self):
        queryset = PIDTuningLog.objects.all()
        controller_id = self.request.query_params.get('controller_id')
        gateway_id = self.request.query_params.get('gateway_id')
        success = self.request.query_params.get('success')

        if controller_id:
            queryset = queryset.filter(controller__controller_id=controller_id)
        if gateway_id:
            queryset = queryset.filter(controller__gateway__gateway_id=gateway_id)
        if success is not None:
            queryset = queryset.filter(success=success.lower() == 'true')

        return queryset.order_by('-created_at')[:500]


class SensorDataViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = SensorData.objects.all()
    serializer_class = SensorDataSerializer

    def get_queryset(self):
        queryset = SensorData.objects.all()
        room_id = self.request.query_params.get('room_id')
        sensor_id = self.request.query_params.get('sensor_id')
        hours = self.request.query_params.get('hours')

        if room_id:
            queryset = queryset.filter(room__room_id=room_id)
        if sensor_id:
            queryset = queryset.filter(sensor_id=sensor_id)
        if hours:
            since = timezone.now() - timedelta(hours=int(hours))
            queryset = queryset.filter(timestamp__gte=since)

        return queryset.order_by('-timestamp')[:1000]


class TemperatureAnomalyViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = TemperatureAnomaly.objects.all()
    serializer_class = TemperatureAnomalySerializer

    def get_queryset(self):
        queryset = TemperatureAnomaly.objects.all()
        room_id = self.request.query_params.get('room_id')
        unresolved = self.request.query_params.get('unresolved')

        if room_id:
            queryset = queryset.filter(room__room_id=room_id)
        if unresolved == 'true':
            queryset = queryset.filter(resolved=False)

        return queryset.order_by('-timestamp')[:500]


class AllHeatmapsView(APIView):
    def get(self, request):
        rooms = ColdRoom.objects.all()
        heatmaps = []

        for room in rooms:
            latest_data = (
                SensorData.objects
                .filter(room=room)
                .order_by('sensor_id', '-timestamp')
                .distinct('sensor_id')
            )

            grid = [
                [None for _ in range(room.cols)]
                for _ in range(room.rows)
            ]

            for data in latest_data:
                row = data.row_position
                col = data.col_position
                if 0 <= row < room.rows and 0 <= col < room.cols:
                    grid[row][col] = {
                        'sensor_id': data.sensor_id,
                        'temperature': data.temperature,
                        'humidity': data.humidity,
                    }

            heatmaps.append({
                'room_id': room.room_id,
                'room_name': room.name,
                'rows': room.rows,
                'cols': room.cols,
                'grid': grid,
                'updated_at': latest_data[0].timestamp if latest_data else timezone.now(),
            })

        return Response(heatmaps)


class AnomalyStatsView(APIView):
    def get(self, request):
        hours = int(request.query_params.get('hours', 24))
        since = timezone.now() - timedelta(hours=hours)

        anomalies = TemperatureAnomaly.objects.filter(timestamp__gte=since)
        total = anomalies.count()
        unresolved = anomalies.filter(resolved=False).count()
        by_type = {}

        for anomaly in anomalies:
            atype = anomaly.anomaly_type
            by_type[atype] = by_type.get(atype, 0) + 1

        return Response({
            'total': total,
            'unresolved': unresolved,
            'by_type': by_type,
            'time_range_hours': hours,
        })


class TuningStatsView(APIView):
    def get(self, request):
        hours = int(request.query_params.get('hours', 24))
        since = timezone.now() - timedelta(hours=hours)

        logs = PIDTuningLog.objects.filter(created_at__gte=since)
        total = logs.count()
        success = logs.filter(success=True).count()
        failed = logs.filter(success=False).count()
        by_reason = {}

        for log in logs:
            reason = log.tuning_reason
            by_reason[reason] = by_reason.get(reason, 0) + 1

        return Response({
            'total': total,
            'success': success,
            'failed': failed,
            'by_reason': by_reason,
            'time_range_hours': hours,
        })
