from aiomqtt import Client, MqttError, Message as MqttMessage
from data_logger import LoggerMgr
import json
import asyncio
from functools import partial
from typing import Callable, Dict, Optional

__all__ = ["MqttClient", "MqttMessage"]


class MqttClient:
    def __init__(
        self,
        default_publish_topic,
        server,
        port,
        username=None,
        password=None,
        subscriptions: Optional[Dict[str, Callable]] = None,
    ):
        self.subscriptions = subscriptions or {}
        self.connected = False
        self.default_publish_topic = default_publish_topic
        self.client_factory = partial(
            Client, server, port, username=username, password=password
        )
        self.mqtt_client_task: Optional[asyncio.Task] = None
        self.client: Optional[Client] = None

    async def __aenter__(self):
        self.mqtt_client_task = asyncio.create_task(self.mqtt_task())
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self.mqtt_client_task.cancel()

    async def mqtt_task(self):
        interval = 5  # Seconds
        while True:
            try:
                async with self.client_factory() as client:
                    self.client = client
                    self.connected = True
                    LoggerMgr.info("Connected to MQTT Server")
                    for topic, _ in self.subscriptions.items():
                        await client.subscribe(topic)
                    async for message in client.messages:
                        for topic, callback in self.subscriptions.items():
                            if message.topic.value == topic:
                                await callback(message)
            except MqttError:
                self.client = None
                self.connected = False
                LoggerMgr.warning(
                    f"Connection lost; Reconnecting in {interval} seconds ..."
                )
                await asyncio.sleep(interval)

    async def publish(self, data, topic=None):
        if self.connected and self.client:
            await self.client.publish(
                topic or self.default_publish_topic, payload=json.dumps(data)
            )
