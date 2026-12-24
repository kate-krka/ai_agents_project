# Агент поддержки магазина онлайн-курсов

Итоговый проект по курсу «Разработка ИИ-агентов». Агент на базе собственного agent loop отвечает на вопросы покупателей, проверяет правила магазина (`rules.md`) и описания курсов (`courses.md`), ищет заказы в SQLite-базе (`shop.db`), считает точные суммы кодом и оформляет возвраты с жесткой проверкой ограничений на стороне инструментов.

## Структура проекта

- `agent.py` — цикл агента (`run_agent`) с лимитами шагов/токенов и логированием трейсов.
- `tools.py` — инструменты агента (доступ к `shop.db`, чтение `rules.md`/`courses.md`, расчет сумм, оформление возврата).
- `shop.sql`, `rules.md`, `courses.md` — исходные данные задачи.
- `eval/dataset.jsonl` — 22 тестовых кейса (basic, rules, courses, refund, limits, security).
- `eval/run_eval.py` — скрипт запуска eval (3 прогона на каждый кейс) и автоматической проверки кодом.
- `eval/results_baseline.json`, `eval/results_after.json` — результаты замеров «до» и «после».
- `Dockerfile`, `.dockerignore`, `requirements.txt` — упаковка агента в изолированную среду.
- `logs/` — JSON-трейсы каждого запуска агента.

## Запуск локально

1. Создайте виртуальное окружение и установите зависимости:
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Создайте файл `.env` в корне проекта (не коммитится в git):
   ```text
   LLM_BASE_URL=[http://77.50.203.6/v1](http://77.50.203.6/v1)
   LLM_API_KEY=<ваш_токен>
   LLM_MODEL=qwen3.6-27b
   ```

3. Инициализируйте базу данных `shop.db`:
   ```powershell
   python -c "import sqlite3; sqlite3.connect('shop.db').executescript(open('shop.sql', encoding='utf-8').read())"
   ```

4. Запустите агента:
   ```powershell
   python agent.py
   ```

5. Запустите eval (22 кейса × 3 прогона = 66 запусков):
   ```powershell
   python eval/run_eval.py results_after.json
   ```

## Запуск в Docker (песочница)

```powershell
docker build -t shop-agent .
docker run -it --rm --env-file .env shop-agent
```