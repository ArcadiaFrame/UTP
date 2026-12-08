# UTP as a shared server (accounts, roles). The standalone app does not need this: see README.md.
# Build and run with docker compose (docker-compose.yml); read docs/SERVER.md first.
FROM python:3.12-slim

# git: for pulling the repository checkout from inside the container (docker compose exec utp git pull)
RUN apt-get update \
 && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory /repo \
 && useradd --create-home --uid 1000 utp \
 && mkdir -p /data /repo \
 && chown utp:utp /data /repo

# Listening (speech to text) for every device that uses the server: faster-whisper, about 150 MB; its model is
# downloaded into /data/whisper on first use. Build with WITH_WHISPER=0 to leave it out.
ARG WITH_WHISPER=1
RUN if [ "$WITH_WHISPER" = "1" ]; then pip install --no-cache-dir faster-whisper; fi

# The image carries a copy of the repository; docker-compose.yml mounts your checkout over it.
COPY --chown=utp:utp . /repo
WORKDIR /repo

ENV UTP_MODE=server \
    UTP_HOME=/data \
    UTP_HOST=0.0.0.0 \
    UTP_PORT=8765 \
    PYTHONUTF8=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER utp
EXPOSE 8765
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os, sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('UTP_PORT', '8765'), timeout=4).status == 200 else 1)"

CMD ["python", "utp/app/server.py"]
