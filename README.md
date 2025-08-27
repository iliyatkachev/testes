# OpenSearch Test Task

## Что реализовано
- Индекс с полями: `title` (text), `content` (text), `content_type` (keyword, 4 варианта).
- Загрузка 5 документов при первом запуске.
- Поиск по ключевому слову в `title` и `content`.
- Сниппет = первые 50 символов `content`.
- Фильтр по `content_type` через радиокнопки.
- Деплой: `docker-compose` (OpenSearch + FastAPI приложение).
- Дополнительно: healthcheck (`/health`), автодокументация (`/docs`).

## Запуск
```bash
docker compose up --build
# приложение доступно на http://localhost:8000
