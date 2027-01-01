# Backend PAH: Python 3.13 con uv.
# Versiones fijadas en pyproject.toml + uv.lock (verificado al implementar).
# .dockerignore excluye .venv del Mac para no romper los symlinks en Linux.

FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv==0.14.0 \
    && uv sync --frozen
COPY . .
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production
EXPOSE 8901
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8901"]
