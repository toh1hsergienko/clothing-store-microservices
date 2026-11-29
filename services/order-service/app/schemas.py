
from pydantic import BaseModel, Field, ConfigDict


class OrderCreate(BaseModel):
    product_id: int = Field(gt=0)

    quantity: int = Field(gt=0)

    payment_method: str = Field(
        min_length=1,
        max_length=50,
    )

    idempotency_key: str = Field(
        min_length=1,
        max_length=100,
    )

    simulate_payment_failure: bool = False


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    order_id: str
    product_id: int
    product_name: str
    quantity: int
    amount: float
    payment_method: str
    status: str
    payment_status: str
