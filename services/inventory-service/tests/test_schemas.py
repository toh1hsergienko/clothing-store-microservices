
import pytest
from pydantic import ValidationError

from app.schemas import (
    StockCreate,
    StockResponse,
    ReservationCreate,
    ReservationResponse,
)


def test_stock_create_success():
    stock = StockCreate(
        product_id=1,
        quantity=20
    )

    assert stock.product_id == 1
    assert stock.quantity == 20


def test_stock_create_zero_quantity():
    stock = StockCreate(
        product_id=1,
        quantity=0
    )

    assert stock.quantity == 0


@pytest.mark.parametrize("product_id", [0, -1, -100])
def test_stock_create_invalid_product_id(product_id):
    with pytest.raises(ValidationError):
        StockCreate(
            product_id=product_id,
            quantity=20
        )


@pytest.mark.parametrize("quantity", [-1, -10])
def test_stock_create_negative_quantity(quantity):
    with pytest.raises(ValidationError):
        StockCreate(
            product_id=1,
            quantity=quantity
        )


def test_stock_response_success():
    stock = StockResponse(
        product_id=1,
        quantity=20,
        reserved=3,
        available=17
    )

    assert stock.available == 17
    assert stock.reserved == 3


def test_reservation_create_success():
    reservation = ReservationCreate(
        order_id="ORDER-123",
        product_id=1,
        quantity=3
    )

    assert reservation.order_id == "ORDER-123"
    assert reservation.quantity == 3


@pytest.mark.parametrize("quantity", [0, -1, -10])
def test_reservation_create_invalid_quantity(quantity):
    with pytest.raises(ValidationError):
        ReservationCreate(
            order_id="ORDER-123",
            product_id=1,
            quantity=quantity
        )


@pytest.mark.parametrize("product_id", [0, -1])
def test_reservation_create_invalid_product_id(product_id):
    with pytest.raises(ValidationError):
        ReservationCreate(
            order_id="ORDER-123",
            product_id=product_id,
            quantity=3
        )


def test_reservation_create_empty_order_id():
    with pytest.raises(ValidationError):
        ReservationCreate(
            order_id="",
            product_id=1,
            quantity=3
        )


def test_reservation_response_success():
    reservation = ReservationResponse(
        order_id="ORDER-123",
        product_id=1,
        quantity=3,
        status="reserved"
    )

    assert reservation.order_id == "ORDER-123"
    assert reservation.status == "reserved"
