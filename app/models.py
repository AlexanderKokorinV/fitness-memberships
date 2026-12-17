from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Plan(Base):
    """Тарифный план абонемента (Разовое, 8 занятий, Безлимит)"""

    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    workouts_limit: Mapped[int | None] = mapped_column(nullable=True)  # Для безлимита - None
    days: Mapped[int] = mapped_column()
    price: Mapped[int] = mapped_column()  # Для цен в рублях (без копеек)


class Client(Base):
    """Клиент фитнес-клуба"""

    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True)

    memberships: Mapped[list["Membership"]] = relationship(back_populates="client", cascade="all, delete-orphan")
    visits: Mapped[list["Visit"]] = relationship(back_populates="client", cascade="all, delete-orphan")


class Membership(Base):
    """Купленный клиентом абонемент"""

    __tablename__ = "memberships"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"))
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"))
    remaining_workouts: Mapped[int | None] = mapped_column(nullable=True)
    purchase_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expiration_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    client: Mapped[Client] = relationship(back_populates="memberships")
    plan: Mapped[Plan] = relationship()


class Visit(Base):
    """Регистрация факта посещения тренировки"""

    __tablename__ = "visits"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"))
    membership_id: Mapped[int] = mapped_column(ForeignKey("memberships.id"))
    visit_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    client: Mapped[Client] = relationship(back_populates="visits")
