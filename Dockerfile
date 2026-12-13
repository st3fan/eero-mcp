FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.9 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev && mkdir data && chown 10001:10001 data && chmod 700 data
COPY server.py oauth.py access_log.py ./
COPY templates/ templates/
USER 10001:10001
ENV UVICORN_PORT=8080
CMD [".venv/bin/uvicorn", "server:app", "--host", "0.0.0.0", "--no-access-log"]
