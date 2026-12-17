# API абонементов фитнес-клуба

Backend-сервис для управления клиентами, продажей абонементов и учетом посещений в фитнес-клубе.

## Стек технологий

- **Python 3.12**
- **FastAPI** — веб-фреймворк и автогенерация документации (Swagger UI / ReDoc)
- **SQLAlchemy 2.0 + SQLite** — ORM и хранение данных
- **Pydantic v2** — валидация входящих данных и нормализация номеров телефонов
- **Poetry** — управление зависимостями
- **pytest + pytest-cov** — тестирование (покрытие 94%)
- **ruff + mypy** — контроль стиля и статическая проверка типов

## Установка и запуск

1. **Клонируйте репозиторий и перейдите в директорию проекта:**
   ```
   git clone https://github.com/AlexanderKokorinV/fitness-memberships.git
   cd fitness-memberships
   ```

2. **Установите зависимости через Poetry:**
   ```
   poetry install
   ```

3. **Запустите сервер:**
   ```
   poetry run fastapi dev app/main.py
   ```
   *(Либо через Uvicorn: `poetry run uvicorn app.main:app --reload`)*

   После запуска интерактивная документация Swagger UI будет доступна по адресу:
   **http://127.0.0.1:8000/docs**

   При старте приложения автоматически создается база данных SQLite (`test.db`) и заполняются стартовые тарифы («Разовое», «8 занятий», «Безлимит»).

## Запуск тестов и линтеров

- **Запуск тестов с отчетом о покрытии:**
  ```
  poetry run pytest --cov=app --cov-report=term-missing
  ```

- **Проверка кода линтером и тайп-чекером:**
  ```
  poetry run ruff check .
  poetry run mypy .
  ```

## Примеры запросов (`curl`)

### 1. Получить список тарифов
```
curl -X GET http://127.0.0.1:8000/plans
```

### 2. Зарегистрировать нового клиента
```
curl -X POST http://127.0.0.1:8000/clients \
  -H "Content-Type: application/json" \
  -d '{"name": "Иван Иванов", "phone": "+7 (999) 123-45-67"}'
```

### 3. Найти клиента по номеру телефона (поддерживает разные форматы)
```
curl -X GET "http://127.0.0.1:8000/clients?phone=89991234567"
```

### 4. Продать абонемент клиенту (`plan_id = 1` — «Разовое»)
```
curl -X POST http://127.0.0.1:8000/clients/1/memberships \
  -H "Content-Type: application/json" \
  -d '{"plan_id": 1}'
```

### 5. Отметить посещение тренировки
```
curl -X POST http://127.0.0.1:8000/clients/1/visits
```

### 6. Посмотреть историю посещений клиента
```
curl -X GET http://127.0.0.1:8000/clients/1/visits
```