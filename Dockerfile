FROM python:3.13-slim-bookworm AS dependencies
COPY --from=ghcr.io/astral-sh/uv:0.8.15 /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache --no-python-downloads

FROM python:3.13-slim-bookworm
ENV PATH="/srv/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENVIRONMENT=production \
    DEBUG=false \
    LOG_TO_FILE=false \
    PORT=8000
WORKDIR /srv
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin backend \
    && install -d -o backend -g backend /srv/mail-preview
COPY --from=dependencies /srv/.venv /srv/.venv
COPY alembic.ini ./
COPY alembic/ alembic/
COPY app/ app/
COPY deploy/start.sh deploy/start.sh
USER backend
EXPOSE 8000
CMD ["bash", "deploy/start.sh"]
