from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def normalize_phone(value: str) -> str:
    """Очищает номер телефона и приводит его к единому формату"""
    cleaned = value.strip()
    digits = "".join(ch for ch in cleaned if ch.isdigit())

    if len(digits) < 7 or len(digits) > 15 or any(ch not in "+0123456789 ()-" for ch in cleaned) or "+" in cleaned[1:]:
        raise ValueError("Некорректный формат телефона")

    if len(digits) == 11 and digits[0] in ("7", "8"):
        return f"+7{digits[1:]}"  # Российские номера приводятся к единому виду +7XXXXXXXXXX
    return f"+{digits}"  # Для международных номеров


class PlanRead(BaseModel):
    """Схема тарифного плана для ответов API"""

    id: int
    name: str
    workouts_limit: int | None
    days: int
    price: int

    model_config = ConfigDict(from_attributes=True)  # Настройка для Pydantic (чтение данных напрямую из ORM)


class ClientCreate(BaseModel):
    """Схема создания нового клиента с валидацией имени и телефона"""

    name: str = Field(..., min_length=1, max_length=100)
    phone: str = Field(..., min_length=5, max_length=20)

    @field_validator("name")
    @classmethod
    def validate_name_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Имя клиента не может быть пустым")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        return normalize_phone(value)


class MembershipCreate(BaseModel):
    """Схема запроса на покупку абонемента"""

    plan_id: int = Field(..., gt=0)


class MembershipRead(BaseModel):
    """Схема абонемента для ответов API"""

    id: int
    client_id: int
    plan_id: int
    remaining_workouts: int | None
    purchase_date: datetime
    expiration_date: datetime

    model_config = ConfigDict(from_attributes=True)


class ClientRead(BaseModel):
    """Схема клиента с его активным абонементом (или None)"""

    id: int
    name: str
    phone: str
    active_membership: MembershipRead | None = None

    model_config = ConfigDict(from_attributes=True)


class VisitCreateResponse(BaseModel):
    """Схема ответа при отметке посещения (включает остаток занятий)"""

    id: int
    client_id: int
    membership_id: int
    visit_date: datetime
    remaining_workouts: int | None


class VisitRead(BaseModel):
    """Схема элемента истории посещений"""

    id: int
    client_id: int
    membership_id: int
    visit_date: datetime

    model_config = ConfigDict(from_attributes=True)
