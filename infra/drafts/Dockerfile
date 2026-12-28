# Dockerfile draft (ENG-002). Docker builds the root Dockerfile, not this copy; copying it over the root Dockerfile is an owner step
# (see infra/drafts/ACTIVATION.md).
# Genoarch: one image serving the FastAPI API and the static web app (web/).
# The compact index and calibration in web/data/ are committed, so the build needs no data download.
#
# Changes against the root Dockerfile (ENG-002): the packages come from the hash-pinned requirements.lock, so the image holds exactly the
# versions that CI tested and pip refuses any file whose hash differs. The lock was resolved with Python 3.12; keep the base image on 3.12.
#
# PIN_BY_DIGEST_OWNER_STEP: the base image below is a moving tag. No registry digest was read for this draft, so none is written. Read the
# digest of python:3.12-slim for the platform the image runs on (the registry page or `docker buildx imagetools inspect python:3.12-slim`),
# then write `FROM python:3.12-slim@sha256:<digest>` here. Dependabot (docker ecosystem) proposes later digest changes.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860 \
    PYTHONPATH=/app/core:/app/api \
    GENOARCH_INDEX=/app/web/data/index.json.gz \
    GENOARCH_CALIBRATION=/app/web/data/calibration.json \
    GENOARCH_WEB_DIR=/app/web

WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir --require-hashes --no-deps -r requirements.lock
COPY core ./core
COPY api ./api
COPY web ./web
RUN sed -i 's|<head>|<head>\n<meta name="genoarch-server" content="detect">|' web/index.html
RUN useradd --create-home --uid 1000 genoarch
USER genoarch

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT', '7860'))" || exit 1
CMD ["sh", "-c", "exec uvicorn genoarch_api.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
