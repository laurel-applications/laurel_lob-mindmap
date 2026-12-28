# The image of the mind map application.
#
# The database connection comes from the environment: DATABASE_URL carries the
# whole connection string (DB_HOST, DB_NAME, DB_USER, DB_PASSWORD and DB_PORT
# are the alternative). No credential value is ever baked into the image: the
# compose file reads them from a local .env file.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=80 \
    SEED_ON_START=0

WORKDIR /app

# libcap2-bin brings setcap: the python binary needs the capability to bind
# the privileged port 80 without running the container as root.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libcap2-bin \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY docker ./docker
COPY scripts ./scripts
COPY sql ./sql
COPY wsgi.py ./

# A non-root user owns the application. The capability to bind port 80 lives
# in the python binary, so gunicorn can listen on 80 without being root.
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && setcap cap_net_bind_service=+ep "$(readlink -f "$(command -v python3)")" \
    && chown -R appuser:appuser /app \
    && chmod +x /app/docker/entrypoint.sh

USER appuser

EXPOSE 80

# The static file is public: the instance may ask for a password.
# The start period covers the wait for the database (up to 60 s), so a slow
# server never marks a starting container as unhealthy.
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD python -c "import urllib.request; raise SystemExit(0 if urllib.request.urlopen('http://127.0.0.1:80/static/css/app.css', timeout=4).status == 200 else 1)"

ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["gunicorn", "--preload", "--bind", "0.0.0.0:80", "--workers", "3", "--timeout", "120", "--access-logfile", "-", "--error-logfile", "-", "wsgi:app"]
