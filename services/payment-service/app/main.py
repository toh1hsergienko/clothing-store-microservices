
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Payment
from .schemas import PaymentCreate, PaymentResponse


Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Payment Service",
    description="Микросервис оплаты заказов магазина одежды",
    version="1.0.0",
)



@app.post(
    "/api/v1/payments",
    response_model=PaymentResponse,
    status_code=201,
)
def create_payment(
    data: PaymentCreate,
    db: Session = Depends(get_db),
):
    # Проверяем, не обрабатывался ли этот запрос ранее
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

    # Проверяем, не существует ли уже платежа для заказа
    order_payment = db.query(Payment).filter(
        Payment.order_id == data.order_id
    ).first()

    if order_payment:
        raise HTTPException(
            status_code=409,
            detail="Payment already exists for this order",
        )

    # Имитация работы платежного шлюза
    if data.simulate_failure:
        payment_status = "FAILED"
    else:
        payment_status = "SUCCEEDED"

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

    return payment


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
