# PR Reviewer Assignment Service (Test Task, Fall 2025)

## Стек

- **Язык:** Python 3.11
- **Фреймворк:** FastAPI
- **БД:** PostgreSQL 15 (через Docker)
- **ORM:** SQLAlchemy 2.x
- **ASGI-сервер:** Uvicorn
- **Контейнеризация:** Docker, docker-compose

## Запуск

```bash
docker-compose up --build
```

## После запуска

Cервис доступен на http://localhost:8080

Swagger UI: http://localhost:8080/docs

health-check: GET http://localhost:8080/health