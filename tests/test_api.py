from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import utc_now
from app.models import Membership


def test_list_plans(client: TestClient) -> None:
    """Проверка стартовых тарифов при запуске"""
    response = client.get("/plans")
    assert response.status_code == 200
    plans = response.json()
    assert len(plans) == 3
    assert [p["name"] for p in plans] == ["Разовое", "8 занятий", "Безлимит"]


def test_duplicate_phone_returns_409(client: TestClient) -> None:
    """Повторная регистрация с тем же телефоном возвращает 409"""
    first = client.post("/clients", json={"name": "Иван Иванов", "phone": "+7 (999) 123-45-67"})
    assert first.status_code == 201
    assert first.json()["phone"] == "+79991234567"

    # Попытка зарегистрировать с тем же номером, но в другом формате (через 8)
    duplicate = client.post("/clients", json={"name": "Петр Петров", "phone": "89991234567"})
    assert duplicate.status_code == 409


def test_visit_decrements_workouts_and_blocks_when_zero(client: TestClient) -> None:
    """Посещение списывает занятие, при остатке 0 возвращает 400"""
    # Создаем клиента
    res_client = client.post("/clients", json={"name": "Анна Смирнова", "phone": "+79990001122"})
    client_id = res_client.json()["id"]

    # Покупаем тариф id=1 ("Разовое", 1 занятие)
    res_membership = client.post(f"/clients/{client_id}/memberships", json={"plan_id": 1})
    assert res_membership.status_code == 201
    assert res_membership.json()["remaining_workouts"] == 1

    # Первое посещение — успешно, остаток становится 0
    visit_1 = client.post(f"/clients/{client_id}/visits")
    assert visit_1.status_code == 201
    assert visit_1.json()["remaining_workouts"] == 0

    # Второе посещение — занятия закончились, ожидаем 400
    visit_2 = client.post(f"/clients/{client_id}/visits")
    assert visit_2.status_code == 400
    assert visit_2.json()["detail"] == "Нет активного абонемента"


def test_unlimited_membership_does_not_decrement_workouts(client: TestClient) -> None:
    """У безлимита занятия не списываются (remaining_workouts остается None)"""
    res_client = client.post("/clients", json={"name": "Максим Соколов", "phone": "+79990003344"})
    client_id = res_client.json()["id"]

    # Покупаем тариф id=3 ("Безлимит", workouts_limit=None)
    res_membership = client.post(f"/clients/{client_id}/memberships", json={"plan_id": 3})
    assert res_membership.status_code == 201
    assert res_membership.json()["remaining_workouts"] is None

    # Отмечаем два посещения подряд
    for _ in range(2):
        visit = client.post(f"/clients/{client_id}/visits")
        assert visit.status_code == 201
        assert visit.json()["remaining_workouts"] is None

    # Проверяем, что оба визита записались в историю
    history = client.get(f"/clients/{client_id}/visits")
    assert history.status_code == 200
    assert len(history.json()) == 2


def test_second_active_membership_returns_409(client: TestClient) -> None:
    """Второй активный абонемент купить нельзя (409)"""
    res_client = client.post("/clients", json={"name": "Елена Козлова", "phone": "+79990005566"})
    client_id = res_client.json()["id"]

    # Покупаем первый абонемент (id=2, 8 занятий)
    first_buy = client.post(f"/clients/{client_id}/memberships", json={"plan_id": 2})
    assert first_buy.status_code == 201

    # Пытаемся сразу купить второй абонемент
    second_buy = client.post(f"/clients/{client_id}/memberships", json={"plan_id": 1})
    assert second_buy.status_code == 409


def test_expired_membership_blocks_visit_and_allows_new_purchase(
    client: TestClient, db_session: Session
) -> None:
    """Истекший абонемент не дает пройти (400), но позволяет купить новый"""
    res_client = client.post("/clients", json={"name": "Олег Новиков", "phone": "+79990007788"})
    client_id = res_client.json()["id"]

    res_membership = client.post(f"/clients/{client_id}/memberships", json={"plan_id": 2})
    membership_id = res_membership.json()["id"]

    # Искусственно сдвигаем дату окончания в прошлое
    membership = db_session.get(Membership, membership_id)
    assert membership is not None
    membership.expiration_date = utc_now() - timedelta(minutes=1)
    db_session.commit()

    # Посещение по просроченному абонементу запрещено
    visit = client.post(f"/clients/{client_id}/visits")
    assert visit.status_code == 400

    # Покупка нового абонемента теперь разрешена
    new_buy = client.post(f"/clients/{client_id}/memberships", json={"plan_id": 1})
    assert new_buy.status_code == 201


def test_find_client_by_phone_and_validation(client: TestClient) -> None:
    """Поиск по телефону (включая разные форматы) и ошибка валидации 422"""
    client.post("/clients", json={"name": "Дмитрий Волков", "phone": "+79998887766"})

    # Поиск через 8 без плюса должен найти клиента
    found = client.get("/clients", params={"phone": "8 (999) 888-77-66"})
    assert found.status_code == 200
    assert found.json()["name"] == "Дмитрий Волков"

    # Несуществующий номер возвращает 404
    not_found = client.get("/clients", params={"phone": "89990000000"})
    assert not_found.status_code == 404

    # Пустое имя возвращает 422
    invalid = client.post("/clients", json={"name": "   ", "phone": "+79991112233"})
    assert invalid.status_code == 422