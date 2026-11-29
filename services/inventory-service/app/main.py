
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Stock, Reservation
from .schemas import (
    StockCreate,
    StockResponse,
    ReservationCreate,
    ReservationResponse,
)

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Inventory Service",
    description="Микросервис складских остатков магазина одежды",
    version="1.0.0",
)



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


@app.get("/api/v1/stock/{product_id}", response_model=StockResponse)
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
    ).first()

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
