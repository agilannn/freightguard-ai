# Stage 1: Build React + PWA frontend
FROM node:22-slim AS frontend-build
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python FastAPI backend
FROM python:3.12-slim
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY src/ ./src/
COPY run_pipeline.py ./
COPY --from=frontend-build /app/frontend/dist ./frontend/dist

# Generate data, POSIX-path manifest, models & plots directly inside the Linux runtime
# so joblib/scikit-learn/numpy versions always match 100% (no Windows->Linux pickle mismatch)
RUN python run_pipeline.py

EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
