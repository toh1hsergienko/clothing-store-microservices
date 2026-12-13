
import pytest
from pydantic import ValidationError

from app.schemas import PaymentCreate, PaymentResponse


def get_valid_payment():
    return {
        "order_id": "ORDER-123",
        "amount": 2500.0,
        "payment_method": "card",
        "idempotency_key": "payment-key-123",
    }


def test_payment_create_success():
    payment = PaymentCreate(**get_valid_payment())

    assert payment.order_id == "ORDER-123"
    assert payment.amount == 2500.0
    assert payment.payment_method == "card"
    assert payment.idempotency_key == "payment-key-123"


def test_payment_create_default_simulate_failure():
    payment = PaymentCreate(**get_valid_payment())

    assert payment.simulate_failure is False


def test_payment_create_simulate_failure_true():
    data = get_valid_payment()
    data["simulate_failure"] = True

    payment = PaymentCreate(**data)

    assert payment.simulate_failure is True


@pytest.mark.parametrize("field", [
    "order_id",
    "payment_method",
    "idempotency_key",
])
def test_payment_create_empty_required_string(field):
    data = get_valid_payment()
    data[field] = ""

    with pytest.raises(ValidationError):
        PaymentCreate(**data)


@pytest.mark.parametrize("amount", [0, -1, -100.5])
def test_payment_create_invalid_amount(amount):
    data = get_valid_payment()
    data["amount"] = amount

    with pytest.raises(ValidationError):
        PaymentCreate(**data)


@pytest.mark.parametrize("field", [
    "order_id",
    "payment_method",
    "idempotency_key",
])
def test_payment_create_missing_required_field(field):
    data = get_valid_payment()
    data.pop(field)

    with pytest.raises(ValidationError):
        PaymentCreate(**data)


def test_payment_response_success():
    payment = PaymentResponse(
        id=1,
        order_id="ORDER-123",
        amount=2500.0,
        payment_method="card",
        status="completed",
        idempotency_key="payment-key-123",
    )

    assert payment.id == 1
    assert payment.order_id == "ORDER-123"
    assert payment.amount == 2500.0
    assert payment.status == "completed"
