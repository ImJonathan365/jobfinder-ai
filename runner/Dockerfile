FROM node:24.24.0-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS cli
WORKDIR /cli
COPY cli/package*.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
RUN cp node_modules/@openai/codex-linux-*/vendor/*/bin/codex /usr/local/bin/ && \
    cp node_modules/@openai/codex-linux-*/vendor/*/codex-resources/bwrap /usr/local/bin/ && \
    codex --version && bwrap --version

FROM python:3.13.18-slim-bookworm@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7 AS checks
RUN install -d -m 0700 -o 1000 -g 1000 /codex-home /run/egress /run/secrets
ENV CODEX_HOME=/codex-home HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /opt/jobfinder
USER 1000:1000
COPY config.toml /etc/codex/config.toml
COPY isolation.py process.py test_process.py ./

FROM checks
COPY --from=cli /usr/local/bin/codex /usr/local/bin/codex
COPY --from=cli /usr/local/bin/bwrap /usr/local/bin/bwrap
COPY assessment.py assessment.json resume.json offline.py test_inference.py ./
COPY account.py test_account.py egress.py ./
COPY usage.py live.py ./
