from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine, get_db
from app.models import Client, Membership, Plan, Visit
from app.schemas import (
    ClientCreate,
    ClientRead,
    MembershipCreate,
    MembershipRead,
    PlanRead,
    VisitCreateResponse,
    VisitRead,
    normalize_phone,
)

INITIAL_PLANS = [
    {"id": 1, "name": "Разовое", "workouts_limit": 1, "days": 7, "price": 1000},
    {"id": 2, "name": "8 занятий", "workouts_limit": 8, "days": 30, "price": 6000},
    {"id": 3, "name": "Безлимит", "workouts_limit": None, "days": 30, "price": 9000},
]


def seed_plans(db: Session) -> None:
    """Создает стартовые тарифы при запуске приложения"""
    for plan_data in INITIAL_PLANS:
        exists = db.get(Plan, plan_data["id"])
        if exists is None:
            db.add(Plan(**plan_data))
    db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Инициализирует таблицы и заполняет стартовые тарифы при старте сервера"""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_plans(db)
    yield


app = FastAPI(title="API абонементов фитнес-клуба", lifespan=lifespan)
DbDep = Annotated[Session, Depends(get_db)]


def utc_now() -> datetime:
    return datetime.now(UTC)


def get_active_membership(db: Session, client_id: int) -> Membership | None:
    """Возвращает активный абонемент клиента (не истек срок и остались тренировки)"""
    now = utc_now()
    stmt = select(Membership).where(Membership.client_id == client_id).order_by(Membership.id.desc())
    memberships = db.scalars(stmt).all()

    for m in memberships:
        # SQLite хранит datetime без часового пояса, поэтому приводим к UTC для корректного сравнения
        expiration_date = (
            m.expiration_date.replace(tzinfo=UTC) if m.expiration_date.tzinfo is None else m.expiration_date
        )
        not_expired = expiration_date > now
        has_workouts = m.remaining_workouts is None or m.remaining_workouts > 0
        if not_expired and has_workouts:
            return m
    return None


def get_client_or_404(db: Session, client_id: int) -> Client:
    client = db.get(Client, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Клиент не найден")
    return client


def build_client_response(db: Session, client: Client) -> ClientRead:
    active = get_active_membership(db, client.id)
    return ClientRead(
        id=client.id,
        name=client.name,
        phone=client.phone,
        active_membership=MembershipRead.model_validate(active) if active else None,
    )


@app.get("/plans", response_model=list[PlanRead])
def list_plans(db: DbDep) -> Sequence[Plan]:
    """Возвращает список всех доступных тарифов"""
    return db.scalars(select(Plan).order_by(Plan.id)).all()


@app.post("/clients", response_model=ClientRead, status_code=201)
def create_client(payload: ClientCreate, db: DbDep) -> ClientRead:
    """Регистрирует нового клиента (при дубле телефона возвращает 409)"""
    client = Client(name=payload.name, phone=payload.phone)
    db.add(client)
    try:
        db.commit()
        db.refresh(client)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Клиент с таким телефоном уже существует")
    return build_client_response(db, client)


@app.get("/clients", response_model=ClientRead)
def find_client_by_phone(
    db: DbDep,
    phone: str = Query(..., min_length=5, description="Номер телефона клиента"),
) -> ClientRead:
    """Эндпоинт поиска клиента по телефону на ресепшене"""
    try:
        normalized_phone = normalize_phone(phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    client = db.scalar(select(Client).where(Client.phone == normalized_phone))
    if client is None:
        raise HTTPException(status_code=404, detail="Клиент не найден")
    return build_client_response(db, client)


@app.get("/clients/{client_id}", response_model=ClientRead)
def get_client(client_id: int, db: DbDep) -> ClientRead:
    """Возвращает данные клиента и его активный абонемент (или null)"""
    client = get_client_or_404(db, client_id)
    return build_client_response(db, client)


@app.post("/clients/{client_id}/memberships", response_model=MembershipRead, status_code=201)
def sell_membership(client_id: int, payload: MembershipCreate, db: DbDep) -> Membership:
    """Продает клиенту абонемент, если у него нет другого активного абонемента"""
    client = get_client_or_404(db, client_id)
    plan = db.get(Plan, payload.plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Тариф не найден")

    if get_active_membership(db, client.id) is not None:
        raise HTTPException(status_code=409, detail="У клиента уже есть активный абонемент")

    now = utc_now()
    membership = Membership(
        client_id=client.id,
        plan_id=plan.id,
        remaining_workouts=plan.workouts_limit,
        purchase_date=now,
        expiration_date=now + timedelta(days=plan.days),
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership


@app.post("/clients/{client_id}/visits", response_model=VisitCreateResponse, status_code=201)
def record_visit(client_id: int, db: DbDep) -> VisitCreateResponse:
    """Отмечает посещение тренировки и списывает 1 занятие (кроме безлимита)"""
    client = get_client_or_404(db, client_id)
    active = get_active_membership(db, client.id)
    if active is None:
        raise HTTPException(status_code=400, detail="Нет активного абонемента")

    if active.remaining_workouts is not None:
        active.remaining_workouts -= 1

    visit = Visit(
        client_id=client.id,
        membership_id=active.id,
        visit_date=utc_now(),
    )
    db.add(visit)
    db.commit()
    db.refresh(visit)
    db.refresh(active)

    return VisitCreateResponse(
        id=visit.id,
        client_id=visit.client_id,
        membership_id=visit.membership_id,
        visit_date=visit.visit_date,
        remaining_workouts=active.remaining_workouts,
    )


@app.get("/clients/{client_id}/visits", response_model=list[VisitRead])
def get_client_visits(client_id: int, db: DbDep) -> Sequence[Visit]:
    """Возвращает историю посещений клиента (новые сверху)"""
    get_client_or_404(db, client_id)
    stmt = select(Visit).where(Visit.client_id == client_id).order_by(Visit.visit_date.desc(), Visit.id.desc())
    return db.scalars(stmt).all()
