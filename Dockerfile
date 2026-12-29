FROM node:24.24.0-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS frontend
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm test && npm run build

FROM python:3.13.18-slim-bookworm@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7 AS python

FROM python AS dependencies
RUN pip install --no-cache-dir uv==0.12.19
WORKDIR /srv
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache

FROM dependencies AS test-dependencies
RUN uv sync --locked --no-install-project --no-cache

FROM python AS tex
ADD --checksum=sha256:8533d07f9ccbd7a65824b9e0459041bca34af1eb33daba48f59215593753a3b7 https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%400.17.0/tectonic-0.17.0-x86_64-unknown-linux-musl.tar.gz /tmp/tectonic.tar.gz
RUN tar -xzf /tmp/tectonic.tar.gz -C /usr/local/bin tectonic && tectonic --version
ENV HOME=/opt/tex
WORKDIR /opt/tex
RUN printf '%s\n' '\documentclass[11pt]{article}' '\usepackage[margin=0.8in]{geometry}' '\begin{document}' '\textbf{Résumé} \textbullet{} Español \textbackslash{} \textasciitilde{} \textasciicircum{}' '\end{document}' > warm.tex && tectonic --untrusted warm.tex
RUN for size in 10 11 12; do \
      sed -e "s/11pt/${size}pt/" -e '/^\\begin{document}/a {\\Large\\bfseries Name} {\\large\\bfseries Heading}' warm.tex > layout.tex && \
      tectonic --untrusted layout.tex || exit 1; \
    done && chmod 0444 .cache/tectonic/formats/*.fmt
USER 1000:1000
RUN --network=none tectonic --only-cached --untrusted --outdir /tmp warm.tex

FROM python AS runtime
WORKDIR /srv
ENV PATH="/srv/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN install -d -m 0770 -o 1000 -g 1000 /data/artifacts
COPY --from=tex /usr/local/bin/tectonic /usr/local/bin/
COPY --from=tex /opt/tex/.cache /opt/tex/.cache
COPY --from=dependencies /srv/.venv .venv
COPY backend/alembic.ini ./
COPY backend/alembic/ alembic/
COPY backend/app/ app/
COPY backend/tests/ tests/
COPY --from=frontend /ui/dist static/
USER 1000:1000
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --no-access-log --no-proxy-headers"]

FROM runtime AS tests
COPY --from=test-dependencies /srv/.venv .venv

FROM runtime AS production
