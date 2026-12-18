# Base image is configurable so a blocked/rate-limited Docker Hub can be
# replaced by a mirror without editing this file:
#   PYTHON_IMAGE=public.ecr.aws/docker/library/python:3.12.8-slim-bookworm
ARG PYTHON_IMAGE=python:3.12.8-slim-bookworm
FROM ${PYTHON_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Build dependencies for mysqlclient; libmariadb3 and libfribidi0 are kept at runtime
# (libfribidi0 enables Pillow RTL Persian PDF shaping).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        pkg-config \
        default-libmysqlclient-dev \
        libmariadb3 \
        libfribidi0 \
    && apt-mark manual libmariadb3 libfribidi0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && apt-get purge -y --auto-remove build-essential pkg-config \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

COPY --chown=app:app . .

RUN chmod +x entrypoint.sh \
    && mkdir -p /app/staticfiles /app/media \
    && chown -R app:app /app/staticfiles /app/media

USER app

EXPOSE 8000

ENTRYPOINT ["./entrypoint.sh"]
