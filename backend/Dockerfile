FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements/base.txt .
RUN pip install --no-cache-dir --require-hashes -r base.txt
COPY config ./config
COPY apps ./apps
COPY manage.py .
RUN useradd --system --uid 10001 app
USER app
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]
