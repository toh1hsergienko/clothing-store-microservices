
import json
import os
import logging

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message


logger = logging.getLogger(__name__)


class RabbitMQClient:
    """Клиент для взаимодействия с RabbitMQ."""

    def __init__(self):
        self.url = os.getenv(
            "RABBITMQ_URL",
            "amqp://guest:guest@localhost:5672/"
        )

        self.connection = None
        self.channel = None
        self.exchange = None

    async def connect(self):
        """Устанавливает подключение к RabbitMQ."""

        self.connection = await aio_pika.connect_robust(
            self.url
        )

        self.channel = await self.connection.channel()

        await self.channel.set_qos(prefetch_count=10)

        self.exchange = await self.channel.declare_exchange(
            "clothing.events",
            ExchangeType.TOPIC,
            durable=True
        )

        logger.info("RabbitMQ: подключение установлено")

    async def publish(self, routing_key: str, data: dict):
        """Публикует событие в RabbitMQ."""

        if self.exchange is None:
            raise RuntimeError("RabbitMQ не подключен")

        message = Message(
            body=json.dumps(
                data,
                ensure_ascii=False
            ).encode("utf-8"),
            content_type="application/json",
            delivery_mode=DeliveryMode.PERSISTENT
        )

        await self.exchange.publish(
            message,
            routing_key=routing_key
        )

        logger.info(
            "RabbitMQ: опубликовано событие %s",
            routing_key
        )

    async def consume(
        self,
        queue_name: str,
        routing_keys: list,
        callback
    ):
        """
        Создаёт очередь и запускает получение событий.

        queue_name — название очереди.
        routing_keys — список ключей маршрутизации.
        callback — функция обработки события.
        """

        if self.channel is None or self.exchange is None:
            raise RuntimeError("RabbitMQ не подключен")

        queue = await self.channel.declare_queue(
            queue_name,
            durable=True
        )

        for routing_key in routing_keys:
            await queue.bind(
                self.exchange,
                routing_key=routing_key
            )

        await queue.consume(
            self._message_handler(callback)
        )

        logger.info(
            "RabbitMQ Consumer запущен. Очередь: %s",
            queue_name
        )

    @staticmethod
    def _message_handler(callback):
        """Создаёт обработчик входящих сообщений."""

        async def handler(message: aio_pika.IncomingMessage):
            async with message.process(requeue=True):
                try:
                    data = json.loads(
                        message.body.decode("utf-8")
                    )

                    await callback(data)

                except Exception:
                    logger.exception(
                        "Ошибка обработки RabbitMQ-события"
                    )
                    raise

        return handler

    async def close(self):
        """Закрывает подключение."""

        if self.connection and not self.connection.is_closed:
            await self.connection.close()

        self.connection = None
        self.channel = None
        self.exchange = None

        logger.info("RabbitMQ: подключение закрыто")


rabbitmq = RabbitMQClient()
