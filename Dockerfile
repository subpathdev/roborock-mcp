FROM python:3.13.18-slim AS build
WORKDIR /src
COPY requirements.lock pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m venv /app \
 && /app/bin/pip install --no-cache-dir -r requirements.lock \
 && /app/bin/pip install --no-cache-dir --no-deps .

FROM python:3.13.18-slim
ARG VERSION=dev
COPY --from=build /app /app
USER 65532:65532
ENV PATH=/app/bin:$PATH DATA_DIR=/data PYTHONUNBUFFERED=1 VERSION=$VERSION
ENTRYPOINT ["roborock-mcp"]
