import json
from channels.generic.websocket import AsyncWebsocketConsumer


class ColdRoomConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.room_id = self.scope['url_route']['kwargs']['room_id']
        self.room_group_name = f'room_{self.room_id}'

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name,
        )
        await self.accept()
        print(f"[WebSocket] 客户端已连接到房间 {self.room_id}")

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name,
        )
        print(f"[WebSocket] 客户端已断开房间 {self.room_id}")

    async def receive(self, text_data):
        pass

    async def sensor_update(self, event):
        data = event['data']
        await self.send(text_data=json.dumps(data))


class GlobalMonitorConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.group_name = 'global_monitor'

        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name,
        )
        await self.accept()
        print("[WebSocket] 全局监控客户端已连接")

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.group_name,
            self.channel_name,
        )

    async def receive(self, text_data):
        pass

    async def sensor_update(self, event):
        data = event['data']
        await self.send(text_data=json.dumps(data))
