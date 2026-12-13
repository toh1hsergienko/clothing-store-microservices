
import uuid
import logging
import os
from contextlib import asynccontextmanager

import aio_pika
from aio_pika import ExchangeType, Message, DeliveryMode

from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Payment
from .schemas import PaymentCreate, PaymentResponse


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


Base.metadata.create_all(bind=engine)


# =====================================================
# RabbitMQ configuration
# =====================================================

RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL",
    "amqp://guest:guest@localhost:5672/",
)

EXCHANGE_NAME = "clothing.events"

rabbitmq_connection = None
rabbitmq_channel = None
rabbitmq_exchange = None

# =====================================================
# RabbitMQ lifecycle
# =====================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    global rabbitmq_connection
    global rabbitmq_channel
    global rabbitmq_exchange

    try:
        rabbitmq_connection = await aio_pika.connect_robust(
            RABBITMQ_URL
        )

        rabbitmq_channel = await rabbitmq_connection.channel()

        rabbitmq_exchange = await rabbitmq_channel.declare_exchange(
            EXCHANGE_NAME,
            ExchangeType.TOPIC,
            durable=True,
        )

        logger.info("Payment Service connected to RabbitMQ")

    except Exception:
        logger.exception("Failed to connect to RabbitMQ")
        raise

    try:
        yield

    finally:
        if rabbitmq_connection and not rabbitmq_connection.is_closed:
            await rabbitmq_connection.close()

        rabbitmq_connection = None
        rabbitmq_channel = None
        rabbitmq_exchange = None

        logger.info("Payment Service disconnected from RabbitMQ")


app = FastAPI(
    title="Payment Service",
    description="Микросервис оплаты заказов магазина одежды",
    version="1.0.0",
    lifespan=lifespan,
)


# =====================================================
# RabbitMQ event publisher
# =====================================================

async def publish_payment_event(
    event_name: str,
    data: dict,
):
    """Публикует событие об изменении статуса платежа."""

    if rabbitmq_exchange is None:
        logger.error(
            "RabbitMQ exchange is unavailable. Event: %s",
            event_name,
        )
        return

    try:
        message = Message(
            body=__import__("json").dumps(
                data,
                ensure_ascii=False,
            ).encode("utf-8"),
            content_type="application/json",
            delivery_mode=DeliveryMode.PERSISTENT,
        )

        await rabbitmq_exchange.publish(
            message,
            routing_key=event_name,
        )

        logger.info(
            "RabbitMQ: published event %s",
            event_name,
        )

    except Exception:
        logger.exception(
            "Failed to publish payment event: %s",
            event_name,
        )


# =====================================================
# Create payment
# =====================================================

@app.post(
    "/api/v1/payments",
    response_model=PaymentResponse,
    status_code=201,
)
def create_payment(
    data: PaymentCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):

    # 1. Проверяем идемпотентность

    existing_payment = db.query(Payment).filter(
        Payment.idempotency_key == data.idempotency_key
    ).first()

    if existing_payment:

        if (
            existing_payment.order_id == data.order_id
            and existing_payment.amount == data.amount
            and existing_payment.payment_method == data.payment_method
        ):
            return existing_payment

        raise HTTPException(
            status_code=409,
            detail="Idempotency key already used",
        )

    # 2. Проверяем существование платежа для заказа

    order_payment = db.query(Payment).filter(
        Payment.order_id == data.order_id
    ).first()

    if order_payment:
        raise HTTPException(
            status_code=409,
            detail="Payment already exists for this order",
        )

    # 3. Имитация работы платежного шлюза

    if data.simulate_failure:
        payment_status = "FAILED"
    else:
        payment_status = "SUCCEEDED"

    # 4. Создаём платеж

    payment = Payment(
        order_id=data.order_id,
        amount=data.amount,
        payment_method=data.payment_method,
        status=payment_status,
        idempotency_key=data.idempotency_key,
    )

    db.add(payment)
    db.commit()
    db.refresh(payment)

    # 5. Формируем событие

    if payment_status == "SUCCEEDED":
        event_name = "payment.completed"
    else:
        event_name = "payment.failed"

    event_data = {
        "event_id": str(uuid.uuid4()),
        "event_type": event_name,
        "payment_id": payment.id,
        "order_id": payment.order_id,
        "amount": payment.amount,
        "payment_method": payment.payment_method,
        "status": payment.status,
    }

    # 6. Публикуем событие после сохранения платежа

    background_tasks.add_task(
        publish_payment_event,
        event_name,
        event_data,
    )

    return payment


# =====================================================
# Get payment
# =====================================================

@app.get(
    "/api/v1/payments/{order_id}",
    response_model=PaymentResponse,
)
def get_payment(
    order_id: str,
    db: Session = Depends(get_db),
):

    payment = db.query(Payment).filter(
        Payment.order_id == order_id
    ).first()

    if payment is None:
        raise HTTPException(
            status_code=404,
            detail="Payment not found",
        )

    return payment
