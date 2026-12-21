FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 GATEWAY_ASSETS=/app/dashboard
WORKDIR /app
COPY services/gateway/pyproject.toml ./
COPY services/gateway/src ./src
RUN pip install --no-cache-dir . && install -d -m 700 -o 1000 -g 1000 /data
COPY apps/dashboard/src ./dashboard
USER 1000:1000
CMD ["python", "-m", "gateway.server"]
