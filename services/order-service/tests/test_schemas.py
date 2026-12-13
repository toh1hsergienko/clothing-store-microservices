
import pytest
from pydantic import ValidationError

from app.schemas import OrderCreate, OrderResponse


def get_valid_order():
    return {
        "product_id": 1,
        "quantity": 2,
        "payment_method": "card",
        "idempotency_key": "order-key-123",
    }


def test_order_create_success():
    order = OrderCreate(**get_valid_order())

    assert order.product_id == 1
    assert order.quantity == 2
    assert order.payment_method == "card"
    assert order.idempotency_key == "order-key-123"


def test_order_create_default_simulate_payment_failure():
    order = OrderCreate(**get_valid_order())

    assert order.simulate_payment_failure is False


def test_order_create_simulate_payment_failure_true():
    data = get_valid_order()
    data["simulate_payment_failure"] = True

    order = OrderCreate(**data)

    assert order.simulate_payment_failure is True


@pytest.mark.parametrize("product_id", [0, -1, -100])
def test_order_create_invalid_product_id(product_id):
    data = get_valid_order()
    data["product_id"] = product_id

    with pytest.raises(ValidationError):
        OrderCreate(**data)


@pytest.mark.parametrize("quantity", [0, -1, -10])
def test_order_create_invalid_quantity(quantity):
    data = get_valid_order()
    data["quantity"] = quantity

    with pytest.raises(ValidationError):
        OrderCreate(**data)


@pytest.mark.parametrize("field", [
    "payment_method",
    "idempotency_key",
])
def test_order_create_empty_required_string(field):
    data = get_valid_order()
    data[field] = ""

    with pytest.raises(ValidationError):
        OrderCreate(**data)


@pytest.mark.parametrize("field", [
    "product_id",
    "quantity",
    "payment_method",
    "idempotency_key",
])
def test_order_create_missing_required_field(field):
    data = get_valid_order()
    data.pop(field)

    with pytest.raises(ValidationError):
        OrderCreate(**data)


def test_order_response_success():
    order = OrderResponse(
        order_id="ORDER-123",
        product_id=1,
        product_name="Футболка",
        quantity=2,
        amount=5000.0,
        payment_method="card",
        status="confirmed",
        payment_status="completed",
    )

    assert order.order_id == "ORDER-123"
    assert order.product_id == 1
    assert order.product_name == "Футболка"
    assert order.quantity == 2
    assert order.amount == 5000.0
    assert order.status == "confirmed"
    assert order.payment_status == "completed"
