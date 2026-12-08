FROM python:3.13-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN useradd --create-home appuser

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appuser backend/ ./backend/
COPY --chown=appuser:appuser data/raw/ ./data/raw/

USER appuser

EXPOSE 8000

CMD ["uvicorn", "backend.src.api:app", "--host", "0.0.0.0", "--port", "8000"]