FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1 OCR_ENGINE=tesseract
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-eng tesseract-ocr-rus \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 medbot && useradd --uid 10001 --gid medbot --create-home medbot
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY alembic.ini .
COPY migrations migrations
COPY medbot medbot
USER medbot
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && exec python -m uvicorn medbot.api:app --host 0.0.0.0 --port 8000"]
