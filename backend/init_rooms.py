import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cold_storage.settings')

import django
django.setup()

from data_ingestion.models import ColdRoom

rooms = [
    {"room_id": "ROOM001", "name": "1号冷库", "rows": 5, "cols": 8},
    {"room_id": "ROOM002", "name": "2号冷库", "rows": 4, "cols": 6},
    {"room_id": "ROOM003", "name": "3号冷库", "rows": 6, "cols": 10},
]

for room_data in rooms:
    ColdRoom.objects.get_or_create(
        room_id=room_data["room_id"],
        defaults=room_data,
    )
    print(f"已创建/更新冷库: {room_data['name']}")

print("初始化完成!")
