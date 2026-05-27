import os
from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cold_storage.settings')

app = Celery('cold_storage')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
