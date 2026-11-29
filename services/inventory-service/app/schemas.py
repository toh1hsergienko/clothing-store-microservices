
from pydantic import BaseModel, Field, ConfigDict


class StockCreate(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(ge=0)


class StockResponse(BaseModel):
    product_id: int
    quantity: int
    reserved: int
    available: int


class ReservationCreate(BaseModel):
    order_id: str = Field(min_length=1, max_length=100)
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class ReservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    order_id: str
    product_id: int
    quantity: int
    status: str
