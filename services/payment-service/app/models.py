
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    UniqueConstraint,
)

from .database import Base


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)

    order_id = Column(String(100), nullable=False, unique=True)

    amount = Column(Float, nullable=False)

    payment_method = Column(String(50), nullable=False)

    status = Column(String(20), nullable=False)

    idempotency_key = Column(
        String(100),
        nullable=False,
        unique=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "order_id",
            name="uq_payment_order",
        ),
    )
