from pydantic import BaseModel, Field, ConfigDict


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    brand: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=100)

    description: str | None = None

    price: float = Field(gt=0)

    color: str
    size: str

class ProductResponse(ProductCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)
