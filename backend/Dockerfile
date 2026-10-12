FROM python:3.11-bookworm

ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

WORKDIR /app

RUN pip install --no-cache-dir --upgrade pip uv

COPY pyproject.toml /app/
RUN uv sync --no-install-project --no-dev
RUN /app/.venv/bin/playwright install --with-deps chromium

COPY . /app/

ENTRYPOINT ["/app/.venv/bin/uvicorn"]
CMD ["app.main:app", "--host", "0.0.0.0", "--port", "8073"]
