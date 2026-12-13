
import pytest
from pydantic import ValidationError

from app.schemas import ProductCreate, ProductResponse


def get_valid_product():
    return {
        "name": "Футболка",
        "brand": "Nike",
        "category": "Одежда",
        "description": "Спортивная футболка",
        "price": 2500.0,
        "color": "Черный",
        "size": "M",
    }


def test_product_create_success():
    product = ProductCreate(**get_valid_product())

    assert product.name == "Футболка"
    assert product.brand == "Nike"
    assert product.price == 2500.0


def test_product_create_without_description():
    data = get_valid_product()
    data.pop("description")

    product = ProductCreate(**data)

    assert product.description is None


@pytest.mark.parametrize("field", ["name", "brand", "category"])
def test_product_create_empty_required_string(field):
    data = get_valid_product()
    data[field] = ""

    with pytest.raises(ValidationError):
        ProductCreate(**data)


@pytest.mark.parametrize("price", [0, -1, -100.5])
def test_product_create_invalid_price(price):
    data = get_valid_product()
    data["price"] = price

    with pytest.raises(ValidationError):
        ProductCreate(**data)


def test_product_create_missing_name():
    data = get_valid_product()
    data.pop("name")

    with pytest.raises(ValidationError):
        ProductCreate(**data)


def test_product_response_success():
    data = get_valid_product()
    data["id"] = 1

    product = ProductResponse(**data)

    assert product.id == 1
    assert product.name == "Футболка"
