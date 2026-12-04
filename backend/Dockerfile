# Build from the repository root: docker build -f backend/Dockerfile -t which-bin-api .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# Code, migrations and the rules contract. Data and schemas live beside the backend so the image is self-contained.
COPY backend/ /app/
COPY data /app/data
COPY schemas /app/schemas
COPY openapi /app/openapi
RUN pip install --upgrade pip && pip install .

ENV DATA_DIR=/app/data SCHEMA_PATH=/app/schemas/region-rules.schema.json APP_ENV=production
RUN useradd --system --uid 10001 app && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/v1/health', timeout=2).status==200 else 1)"
# --timeout-graceful-shutdown lets in-flight requests finish on SIGTERM.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--timeout-graceful-shutdown", "20"]
