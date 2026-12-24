FROM python:3.12-slim

# Создаём непривилегированного пользователя
RUN useradd -m -u 1000 agentuser

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY agent.py tools.py shop.sql rules.md courses.md ./
COPY eval ./eval

# Инициализируем shop.db внутри контейнера и создаём папку для логов
RUN python -c "import sqlite3; sqlite3.connect('shop.db').executescript(open('shop.sql', encoding='utf-8').read())" \
    && mkdir -p /app/logs \
    && chown -R agentuser:agentuser /app

USER agentuser

CMD ["python", "agent.py"]