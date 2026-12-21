FROM node:24-slim AS dashboard
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH" UV_NO_CACHE=1
RUN pip install --no-cache-dir uv==0.14.0 && useradd --uid 10001 --create-home appuser
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --python /usr/local/bin/python
COPY incidentops ./incidentops
COPY fixtures ./fixtures
COPY --from=dashboard /frontend/dist ./frontend/dist
RUN mkdir data && chown -R appuser:appuser data
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=6 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=3)"
CMD ["uvicorn", "incidentops.api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
