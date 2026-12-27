# syntax=docker/dockerfile:1
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PLAYWRIGHT_BROWSERS_PATH=/browsers
WORKDIR /app
COPY requirements.txt .
# Only the small browser without a window. Fonts: Latin, Arabic, Bengali and the like, emoji; without them a page looks broken when it is not.
# libatomic1: the slim image leaves it out and Playwright's own installer needs it.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 procps fonts-noto-core fonts-noto-color-emoji \
 && pip install --only-binary :all: -r requirements.txt && playwright install --with-deps --only-shell chromium \
 && rm -rf /var/lib/apt/lists/* && useradd --system --uid 10001 --no-create-home app
COPY server.py look.py rules.py page.js ./
USER app
ENV HOME=/tmp EYES_BIND=0.0.0.0 EYES_PORT=8110
EXPOSE 8110
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8110/healthz', timeout=4)"]
CMD ["python", "server.py"]
