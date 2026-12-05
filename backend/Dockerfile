# syntax=docker/dockerfile:1
# The same image runs the API, the worker, the migrations and the remote probe agent.

FROM ghcr.io/astral-sh/uv:0.11.8 AS uv

FROM python:3.14-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /build
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
# Non-editable: the package must live in the virtualenv, because only /opt/venv is copied to runtime.
RUN uv sync --locked --no-dev --no-editable

FROM python:3.14-slim AS runtime
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
RUN groupadd --system observatory \
    && useradd --system --gid observatory --home-dir /app --shell /usr/sbin/nologin observatory
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY alembic.ini ./
COPY migrations ./migrations
USER observatory
EXPOSE 8000
CMD ["uvicorn", "observatory.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
