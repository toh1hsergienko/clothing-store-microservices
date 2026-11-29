from fastapi import FastAPI, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Product
from .schemas import ProductCreate, ProductResponse


Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Catalog Service",
    description="Микросервис каталога интернет-магазина одежды",
    version="1.0.0",
)



@app.get(
    "/api/v1/products",
    response_model=list[ProductResponse],
)
def get_products(
    size: str | None = None,
    color: str | None = None,
    brand: str | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(Product)

    if size:
        query = query.filter(Product.size == size)

    if color:
        query = query.filter(Product.color == color)

    if brand:
        query = query.filter(Product.brand == brand)

    return query.all()


@app.get(
    "/api/v1/products/{product_id}",
    response_model=ProductResponse,
)
def get_product(
    product_id: int,
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter(
        Product.id == product_id
    ).first()

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )

    return product


@app.post(
    "/api/v1/products",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_product(
    product_data: ProductCreate,
    db: Session = Depends(get_db),
):
    product = Product(**product_data.model_dump())

    db.add(product)
    db.commit()
    db.refresh(product)

    return product
