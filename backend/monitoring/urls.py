from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'rooms', views.ColdRoomViewSet, basename='room')
router.register(r'sensor-data', views.SensorDataViewSet, basename='sensor-data')
router.register(r'anomalies', views.TemperatureAnomalyViewSet, basename='anomaly')
router.register(r'gateways', views.EdgeGatewayViewSet, basename='gateway')
router.register(r'pid-controllers', views.PIDControllerViewSet, basename='pid-controller')
router.register(r'pid-tuning-logs', views.PIDTuningLogViewSet, basename='pid-tuning-log')

urlpatterns = [
    path('', include(router.urls)),
    path('heatmaps/', views.AllHeatmapsView.as_view(), name='all-heatmaps'),
    path('anomaly-stats/', views.AnomalyStatsView.as_view(), name='anomaly-stats'),
    path('tuning-stats/', views.TuningStatsView.as_view(), name='tuning-stats'),
]
