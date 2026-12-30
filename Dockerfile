# Two steps: build the styles and collect files, then copy only what a server needs.

FROM ghcr.io/astral-sh/uv:0.13-python3.12-trixie-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-dev --group build
COPY . .
# These values are used only while building. The real ones come from .env when the app starts.
ENV SECRET_KEY=only-used-while-building-the-image SITE_URL=http://localhost
RUN uv run --no-sync python manage.py tailwind build \
    && uv run --no-sync python manage.py collectstatic --noinput \
    && uv sync --locked --no-dev \
    && rm -rf .django_tailwind_cli

FROM python:3.15-slim-trixie
RUN useradd --uid 1000 --create-home app \
    && mkdir -p /data/media /data/private \
    && chown -R app:app /data
WORKDIR /app
COPY --from=build /app /app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
CMD ["sh", "deploy/start.sh"]
