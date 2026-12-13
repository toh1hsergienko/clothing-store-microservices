
import asyncio
import aio_pika


async def main():
    connection = await aio_pika.connect_robust(
        "amqp://guest:guest@localhost:5672/"
    )

    async with connection:
        channel = await connection.channel()

        queue = await channel.declare_queue(
            "test_queue",
            durable=True
        )

        await channel.default_exchange.publish(
            aio_pika.Message(body=b"Hello RabbitMQ!"),
            routing_key=queue.name,
        )

        print("Сообщение успешно отправлено в RabbitMQ!")


if __name__ == "__main__":
    asyncio.run(main())
