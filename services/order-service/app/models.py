
from sqlalchemy import Column, Integer, String, Float

from .database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)

    order_id = Column(
        String(100),
        nullable=False,
        unique=True,
        index=True
    )

    product_id = Column(Integer, nullable=False)
    product_name = Column(String(150), nullable=False)
    quantity = Column(Integer, nullable=False)
    amount = Column(Float, nullable=False)

    payment_method = Column(String(50), nullable=False)

    status = Column(String(20), nullable=False)
    payment_status = Column(String(20), nullable=False)

    idempotency_key = Column(
        String(100),
        nullable=False,
        unique=True
    )


class ProcessedEvent(Base):
    """
    Хранит информацию об уже обработанных событиях RabbitMQ.
    Используется для защиты от повторной обработки.
    """

    __tablename__ = "processed_events"

    event_id = Column(
        String(100),
        primary_key=True
    )

    event_type = Column(
        String(100),
        nullable=False
    )
