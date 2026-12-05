FROM node:24-alpine AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /demo
ENV PYTHONUNBUFFERED=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ ./app/
COPY data/ ./data/
COPY tests/ ./tests/
COPY scripts/ ./scripts/
COPY infra/safeose-realm.json ./infra/safeose-realm.json
COPY --from=ui /ui/dist ./frontend/dist
RUN useradd --create-home shopper
USER shopper
CMD ["uvicorn", "app.client:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
