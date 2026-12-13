
from sqlalchemy import (
    Column,
    Integer,
    String,
    UniqueConstraint,
)

from .database import Base


class Stock(Base):
    __tablename__ = "stock"

    id = Column(Integer, primary_key=True, index=True)

    product_id = Column(Integer, nullable=False, unique=True)

    quantity = Column(Integer, nullable=False, default=0)

    reserved = Column(Integer, nullable=False, default=0)


class Reservation(Base):
    __tablename__ = "reservations"

    id = Column(Integer, primary_key=True, index=True)

    order_id = Column(String(100), nullable=False)
    product_id = Column(Integer, nullable=False)
    quantity = Column(Integer, nullable=False)

    status = Column(String(20), nullable=False, default="RESERVED")

    __table_args__ = (
        UniqueConstraint(
            "order_id",
            "product_id",
            name="uq_order_product",
        ),
    )


class ProcessedEvent(Base):
    """Хранит события RabbitMQ, которые уже обработаны."""

    __tablename__ = "processed_events"

    event_id = Column(
        String(100),
        primary_key=True,
    )

    event_type = Column(
        String(100),
        nullable=False,
    )
