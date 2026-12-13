
import uuid
import logging
import os
from contextlib import asynccontextmanager

import httpx

from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    BackgroundTasks,
)

from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Order, ProcessedEvent
from .schemas import OrderCreate, OrderResponse
from .messaging.rabbitmq import rabbitmq


# =====================================================
# Logging
# =====================================================

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)


# =====================================================
# Database
# =====================================================

Base.metadata.create_all(bind=engine)


# =====================================================
# RabbitMQ event consumer
# =====================================================

async def handle_payment_event(event: dict):
    """
    Обрабатывает события оплаты из Payment Service.

    Поддерживаемые события:
    - payment.completed
    - payment.failed
    """

    event_id = event.get("event_id")
    event_type = event.get("event_type")
    order_id = event.get("order_id")

    if not event_id or not event_type or not order_id:
        logger.warning(
            "Получено некорректное событие оплаты: %s",
            event
        )
        return

    if event_type not in (
        "payment.completed",
        "payment.failed",
    ):
        logger.warning(
            "Неизвестный тип события: %s",
            event_type
        )
        return

    # Получаем SQLAlchemy-сессию.
    # get_db() является генератором зависимости FastAPI.

    db_generator = get_db()
    db = next(db_generator)

    try:

        # 1. Проверяем, обрабатывалось ли событие ранее

        processed_event = db.query(ProcessedEvent).filter(
            ProcessedEvent.event_id == event_id
        ).first()

        if processed_event:
            logger.info(
                "Событие %s уже обработано",
                event_id
            )
            return

        # 2. Находим соответствующий заказ

        order = db.query(Order).filter(
            Order.order_id == order_id
        ).first()

        if order is None:
            logger.warning(
                "Заказ %s для события %s не найден",
                order_id,
                event_id
            )
            return

        # 3. Обновляем состояние заказа

        if event_type == "payment.completed":

            order.payment_status = "SUCCEEDED"
            order.status = "CONFIRMED"

            logger.info(
                "Оплата заказа %s подтверждена через RabbitMQ",
                order_id
            )

        elif event_type == "payment.failed":

            order.payment_status = "FAILED"
            order.status = "CANCELLED"

            logger.info(
                "Оплата заказа %s отклонена через RabbitMQ",
                order_id
            )

        # 4. Сохраняем информацию об обработанном событии

        db.add(
            ProcessedEvent(
                event_id=event_id,
                event_type=event_type
            )
        )

        # Изменение заказа и запись события
        # фиксируются одной транзакцией.

        db.commit()

    except Exception:

        db.rollback()

        logger.exception(
            "Ошибка обработки события оплаты для заказа %s",
            order_id
        )

        raise

    finally:
        db_generator.close()


# =====================================================
# RabbitMQ event publisher
# =====================================================

async def publish_order_event(
    event_name: str,
    data: dict,
):
    """Публикует событие заказа."""

    try:

        await rabbitmq.publish(
            routing_key=event_name,
            data=data,
        )

    except Exception:

        logger.exception(
            "Failed to publish RabbitMQ event: %s",
            event_name,
        )


# =====================================================
# Application lifecycle
# =====================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    # Подключаемся к RabbitMQ

    await rabbitmq.connect()

    logger.info(
        "Order Service: RabbitMQ connected"
    )

    # Запускаем Consumer

    await rabbitmq.consume(
        queue_name="order.payment_events",
        routing_keys=[
            "payment.completed",
            "payment.failed",
        ],
        callback=handle_payment_event,
    )

    logger.info(
        "Order Service: Payment Consumer started"
    )

    try:

        yield

    finally:

        await rabbitmq.close()

        logger.info(
            "Order Service: RabbitMQ disconnected"
        )


# =====================================================
# FastAPI application
# =====================================================

app = FastAPI(
    title="Order Service",
    description="Микросервис управления заказами магазина одежды",
    version="1.0.0",
    lifespan=lifespan,
)


# =====================================================
# Microservices URLs
# =====================================================

CATALOG_URL = os.getenv(
    "CATALOG_URL",
    "http://127.0.0.1:8001",
)

INVENTORY_URL = os.getenv(
    "INVENTORY_URL",
    "http://127.0.0.1:8002",
)

PAYMENT_URL = os.getenv(
    "PAYMENT_URL",
    "http://127.0.0.1:8003",
)


# =====================================================
# Create order
# =====================================================

@app.post(
    "/api/v1/orders",
    response_model=OrderResponse,
    status_code=201,
)
def create_order(
    data: OrderCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):

    # 1. Проверяем идемпотентность заказа

    existing_order = db.query(Order).filter(
        Order.idempotency_key == data.idempotency_key
    ).first()

    if existing_order:

        if (
            existing_order.product_id == data.product_id
            and existing_order.quantity == data.quantity
            and existing_order.payment_method == data.payment_method
        ):
            return existing_order

        raise HTTPException(
            status_code=409,
            detail="Idempotency key already used",
        )

    # 2. Получаем информацию о товаре из Catalog Service

    try:

        with httpx.Client(timeout=5.0) as client:

            catalog_response = client.get(
                f"{CATALOG_URL}/api/v1/products/{data.product_id}"
            )

    except httpx.RequestError:

        raise HTTPException(
            status_code=502,
            detail="Catalog service is unavailable",
        )

    if catalog_response.status_code == 404:

        raise HTTPException(
            status_code=404,
            detail="Product not found",
        )

    if catalog_response.status_code != 200:

        raise HTTPException(
            status_code=502,
            detail="Catalog service error",
        )

    product = catalog_response.json()

    amount = product["price"] * data.quantity

    order_id = f"ORDER-{uuid.uuid4().hex[:12].upper()}"

    # 3. Создаём заказ со статусом PENDING

    order = Order(
        order_id=order_id,
        product_id=data.product_id,
        product_name=product["name"],
        quantity=data.quantity,
        amount=amount,
        payment_method=data.payment_method,
        status="PENDING",
        payment_status="NOT_STARTED",
        idempotency_key=data.idempotency_key,
    )

    db.add(order)

    db.commit()

    db.refresh(order)

    # 4. Резервируем товар в Inventory Service

    try:

        with httpx.Client(timeout=5.0) as client:

            inventory_response = client.post(
                f"{INVENTORY_URL}/api/v1/reservations",
                json={
                    "order_id": order_id,
                    "product_id": data.product_id,
                    "quantity": data.quantity,
                },
            )

    except httpx.RequestError:

        order.status = "CANCELLED"

        order.payment_status = "NOT_STARTED"

        db.commit()

        raise HTTPException(
            status_code=502,
            detail="Inventory service is unavailable",
        )

    if inventory_response.status_code != 200:

        order.status = "CANCELLED"

        order.payment_status = "NOT_STARTED"

        db.commit()

        raise HTTPException(
            status_code=409,
            detail="Unable to reserve product",
        )

    # 5. Выполняем оплату через Payment Service

    try:

        with httpx.Client(timeout=5.0) as client:

            payment_response = client.post(
                f"{PAYMENT_URL}/api/v1/payments",
                json={
                    "order_id": order_id,
                    "amount": amount,
                    "payment_method": data.payment_method,
                    "idempotency_key": f"PAY-{order_id}",
                    "simulate_failure": data.simulate_payment_failure,
                },
            )

    except httpx.RequestError:

        # Компенсация: освобождаем резерв

        try:

            with httpx.Client(timeout=5.0) as client:

                client.post(
                    f"{INVENTORY_URL}/api/v1/reservations/{order_id}/release"
                )

        finally:

            order.status = "CANCELLED"

            order.payment_status = "ERROR"

            db.commit()

        raise HTTPException(
            status_code=502,
            detail="Payment service is unavailable",
        )

    if payment_response.status_code not in (200, 201):

        # Компенсация при ошибке платежного сервиса

        with httpx.Client(timeout=5.0) as client:

            client.post(
                f"{INVENTORY_URL}/api/v1/reservations/{order_id}/release"
            )

        order.status = "CANCELLED"

        order.payment_status = "ERROR"

        db.commit()

        raise HTTPException(
            status_code=502,
            detail="Payment service error",
        )

    payment = payment_response.json()

    order.payment_status = payment["status"]

    # 6. Проверяем результат оплаты

    if payment["status"] == "SUCCEEDED":

        order.status = "CONFIRMED"

    else:

        # Компенсация: освобождаем резерв товара

        with httpx.Client(timeout=5.0) as client:

            release_response = client.post(
                f"{INVENTORY_URL}/api/v1/reservations/{order_id}/release"
            )

        if release_response.status_code != 200:

            order.status = "CANCELLED"

            db.commit()

            raise HTTPException(
                status_code=502,
                detail="Payment failed and reservation release failed",
            )

        order.status = "CANCELLED"

    # 7. Сохраняем окончательное состояние заказа

    db.commit()

    db.refresh(order)

    # 8. Публикуем событие подтверждённого заказа

    if order.status == "CONFIRMED":

        background_tasks.add_task(
            publish_order_event,
            "order.confirmed",
            {
                "event_id": str(uuid.uuid4()),
                "event_type": "order.confirmed",
                "order_id": order.order_id,
                "product_id": order.product_id,
                "product_name": order.product_name,
                "quantity": order.quantity,
                "amount": order.amount,
                "payment_status": order.payment_status,
            },
        )

    return order


# =====================================================
# Get order
# =====================================================

@app.get(
    "/api/v1/orders/{order_id}",
    response_model=OrderResponse,
)
def get_order(
    order_id: str,
    db: Session = Depends(get_db),
):

    order = db.query(Order).filter(
        Order.order_id == order_id
    ).first()

    if order is None:

        raise HTTPException(
            status_code=404,
            detail="Order not found",
        )

    return order
