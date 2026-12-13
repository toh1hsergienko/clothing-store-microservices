
import json
import os
import logging
from contextlib import asynccontextmanager
from sqlalchemy.orm import Session, sessionmaker

import aio_pika
from aio_pika import ExchangeType

from fastapi import FastAPI, Depends, HTTPException

from .database import Base, engine, get_db
from .models import Stock, Reservation, ProcessedEvent
from .schemas import (
    StockCreate,
    StockResponse,
    ReservationCreate,
    ReservationResponse,
)


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

Base.metadata.create_all(bind=engine)

# Отдельная фабрика сессий для RabbitMQ Consumer
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
)


# =====================================================
# RabbitMQ configuration
# =====================================================

RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL",
    "amqp://guest:guest@localhost:5672/",
)

EXCHANGE_NAME = "clothing.events"
QUEUE_NAME = "inventory.order_events"

rabbitmq_connection = None
rabbitmq_channel = None


# =====================================================
# RabbitMQ Consumer
# =====================================================

async def handle_order_confirmed(message: aio_pika.IncomingMessage):
    """
    Обрабатывает событие order.confirmed.

    После успешной оплаты:
    1. Проверяет, не обрабатывалось ли событие ранее.
    2. Находит резерв заказа.
    3. Списывает товар со склада.
    4. Переводит резерв в CONFIRMED.
    5. Сохраняет идентификатор события.
    """

    async with message.process(requeue=True):

        event = json.loads(message.body.decode("utf-8"))

        event_id = event.get("event_id")
        event_type = event.get("event_type")
        order_id = event.get("order_id")

        if not event_id or not order_id:
            raise ValueError(
                "Event must contain event_id and order_id"
            )

        if event_type != "order.confirmed":
            raise ValueError(
                f"Unsupported event type: {event_type}"
            )

        with SessionLocal() as db:

            # 1. Проверяем повторную обработку события

            processed = db.query(ProcessedEvent).filter(
                ProcessedEvent.event_id == event_id
            ).first()

            if processed:
                logger.info(
                    "Event %s already processed",
                    event_id,
                )
                return

            # 2. Получаем активные резервы заказа

            reservations = db.query(Reservation).filter(
                Reservation.order_id == order_id,
                Reservation.status == "RESERVED",
            ).all()

            if not reservations:
                raise ValueError(
                    f"No active reservations for order {order_id}"
                )

            # 3. Списываем зарезервированные товары

            for reservation in reservations:

                stock = db.query(Stock).filter(
                    Stock.product_id == reservation.product_id
                ).with_for_update().first()

                if stock is None:
                    raise ValueError(
                        f"Stock not found for product "
                        f"{reservation.product_id}"
                    )

                if (
                    stock.quantity < reservation.quantity
                    or stock.reserved < reservation.quantity
                ):
                    raise ValueError(
                        f"Invalid stock balance for product "
                        f"{reservation.product_id}"
                    )

                stock.quantity -= reservation.quantity
                stock.reserved -= reservation.quantity

                reservation.status = "CONFIRMED"

            # 4. Запоминаем обработанное событие

            db.add(
                ProcessedEvent(
                    event_id=event_id,
                    event_type=event_type,
                )
            )

            # Все изменения фиксируются одной транзакцией

            db.commit()

            logger.info(
                "Order %s successfully confirmed in inventory",
                order_id,
            )


# =====================================================
# Application lifecycle
# =====================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    global rabbitmq_connection
    global rabbitmq_channel

    try:
        # Подключение к RabbitMQ

        rabbitmq_connection = await aio_pika.connect_robust(
            RABBITMQ_URL
        )

        rabbitmq_channel = await rabbitmq_connection.channel()

        await rabbitmq_channel.set_qos(
            prefetch_count=10
        )

        # Получаем общий Exchange

        exchange = await rabbitmq_channel.declare_exchange(
            EXCHANGE_NAME,
            ExchangeType.TOPIC,
            durable=True,
        )

        # Создаём очередь Inventory Service

        queue = await rabbitmq_channel.declare_queue(
            QUEUE_NAME,
            durable=True,
        )

        # Подписываем очередь на события подтверждения заказа

        await queue.bind(
            exchange,
            routing_key="order.confirmed",
        )

        # Запускаем Consumer

        await queue.consume(
            handle_order_confirmed,
        )

        logger.info(
            "Inventory Service connected to RabbitMQ"
        )

        logger.info(
            "Consumer subscribed to order.confirmed"
        )

    except Exception:
        if rabbitmq_connection and not rabbitmq_connection.is_closed:
            await rabbitmq_connection.close()

        rabbitmq_connection = None
        rabbitmq_channel = None

        logger.exception(
            "Failed to initialize RabbitMQ Consumer"
        )

        raise

    try:
        yield

    finally:

        if rabbitmq_connection and not rabbitmq_connection.is_closed:
            await rabbitmq_connection.close()

        rabbitmq_connection = None
        rabbitmq_channel = None

        logger.info(
            "Inventory Service disconnected from RabbitMQ"
        )


app = FastAPI(
    title="Inventory Service",
    description="Микросервис складских остатков магазина одежды",
    version="1.0.0",
    lifespan=lifespan,
)


# =====================================================
# Stock endpoints
# =====================================================

@app.post("/api/v1/stock", response_model=StockResponse)
def create_or_update_stock(
    data: StockCreate,
    db: Session = Depends(get_db),
):

    stock = db.query(Stock).filter(
        Stock.product_id == data.product_id
    ).first()

    if stock is None:

        stock = Stock(
            product_id=data.product_id,
            quantity=data.quantity,
            reserved=0,
        )

        db.add(stock)

    else:

        if data.quantity < stock.reserved:
            raise HTTPException(
                status_code=409,
                detail="Quantity cannot be less than reserved stock",
            )

        stock.quantity = data.quantity

    db.commit()
    db.refresh(stock)

    return {
        "product_id": stock.product_id,
        "quantity": stock.quantity,
        "reserved": stock.reserved,
        "available": stock.quantity - stock.reserved,
    }


@app.get(
    "/api/v1/stock/{product_id}",
    response_model=StockResponse,
)
def get_stock(
    product_id: int,
    db: Session = Depends(get_db),
):

    stock = db.query(Stock).filter(
        Stock.product_id == product_id
    ).first()

    if stock is None:
        raise HTTPException(
            status_code=404,
            detail="Stock not found",
        )

    return {
        "product_id": stock.product_id,
        "quantity": stock.quantity,
        "reserved": stock.reserved,
        "available": stock.quantity - stock.reserved,
    }


# =====================================================
# Reservation endpoints
# =====================================================

@app.post(
    "/api/v1/reservations",
    response_model=ReservationResponse,
)
def reserve_stock(
    data: ReservationCreate,
    db: Session = Depends(get_db),
):

    existing = db.query(Reservation).filter(
        Reservation.order_id == data.order_id,
        Reservation.product_id == data.product_id,
    ).first()

    if existing:

        if (
            existing.quantity == data.quantity
            and existing.status == "RESERVED"
        ):
            return existing

        raise HTTPException(
            status_code=409,
            detail="Reservation already exists",
        )

    stock = db.query(Stock).filter(
        Stock.product_id == data.product_id
    ).with_for_update().first()

    if stock is None:
        raise HTTPException(
            status_code=404,
            detail="Product stock not found",
        )

    available = stock.quantity - stock.reserved

    if available < data.quantity:
        raise HTTPException(
            status_code=409,
            detail="Not enough stock",
        )

    stock.reserved += data.quantity

    reservation = Reservation(
        order_id=data.order_id,
        product_id=data.product_id,
        quantity=data.quantity,
        status="RESERVED",
    )

    db.add(reservation)
    db.commit()
    db.refresh(reservation)

    return reservation


@app.post("/api/v1/reservations/{order_id}/release")
def release_reservation(
    order_id: str,
    db: Session = Depends(get_db),
):

    reservations = db.query(Reservation).filter(
        Reservation.order_id == order_id,
        Reservation.status == "RESERVED",
    ).all()

    if not reservations:
        return {
            "order_id": order_id,
            "message": "No active reservations",
        }

    for reservation in reservations:

        stock = db.query(Stock).filter(
            Stock.product_id == reservation.product_id
        ).first()

        if stock:
            stock.reserved -= reservation.quantity

        reservation.status = "RELEASED"

    db.commit()

    return {
        "order_id": order_id,
        "message": "Reservations released",
    }
