# Backend PAH: Python 3.13 con uv, imagen multi-stage ligera.
# Versiones fijadas en pyproject.toml + uv.lock (verificado al implementar).

FROM python:3.13-slim AS builder
WORKDIR /build
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv==0.14.0 \
    && uv sync --frozen --no-install-project \
    && cp -r /build/.venv /opt/venv

FROM python:3.13-slim
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY . .
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production
EXPOSE 8901
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8901"]
