FROM python:3.12-slim

WORKDIR /code

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY tests ./tests
COPY pytest.ini .

# Команда по умолчанию — веб-сервис. Воркеры переопределяют её
# в docker-compose.yml через свой `command`.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
