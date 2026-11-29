
import uuid

import httpx
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Order
from .schemas import OrderCreate, OrderResponse


Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Order Service",
    description="Микросервис управления заказами магазина одежды",
    version="1.0.0",
)

CATALOG_URL = "http://127.0.0.1:8001"
INVENTORY_URL = "http://127.0.0.1:8002"
PAYMENT_URL = "http://127.0.0.1:8003"



@app.post(
    "/api/v1/orders",
    response_model=OrderResponse,
    status_code=201,
)
def create_order(
    data: OrderCreate,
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

    # 2. Получаем информацию о товаре из Catalog-service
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

    # 4. Резервируем товар в Inventory-service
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

    # 5. Выполняем оплату через Payment-service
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

    db.commit()
    db.refresh(order)

    return order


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
