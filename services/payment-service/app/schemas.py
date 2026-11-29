
from pydantic import BaseModel, Field, ConfigDict


class PaymentCreate(BaseModel):
    order_id: str = Field(min_length=1, max_length=100)

    amount: float = Field(gt=0)

    payment_method: str = Field(
        min_length=1,
        max_length=50,
    )

    idempotency_key: str = Field(
        min_length=1,
        max_length=100,
    )

    simulate_failure: bool = False


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: str
    amount: float
    payment_method: str
    status: str
    idempotency_key: str
