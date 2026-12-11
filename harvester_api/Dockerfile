FROM ghcr.io/astral-sh/uv:0.5.31@sha256:7bff3c3776ec467fc1437960f2c469d8beb30f536a6465a3350c647ccd260ec2 AS uv

FROM python:3.16.0a2-slim@sha256:62de2628c6fb67671f1c6753e2227b2d65f0eef87bb59f14e09257acd44390c6 AS builder

COPY --from=uv /uv /usr/local/bin/uv

WORKDIR /app

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never

COPY pyproject.toml ./
COPY harvester_api/src ./harvester_api/src

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --no-dev


FROM python:3.16.0a2-slim@sha256:62de2628c6fb67671f1c6753e2227b2d65f0eef87bb59f14e09257acd44390c6 AS ffsubsync

ARG FFSUBSYNC_VERSION=0.5.1

COPY --from=uv /uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN --mount=type=cache,target=/root/.cache/uv \
    uv venv /opt/media-doctor/venv \
    && uv pip install --python /opt/media-doctor/venv/bin/python "ffsubsync==${FFSUBSYNC_VERSION}"


FROM python:3.16.0a2-slim@sha256:62de2628c6fb67671f1c6753e2227b2d65f0eef87bb59f14e09257acd44390c6 AS runtime

RUN useradd --system --no-create-home app

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH"


FROM runtime AS doctor

ARG CLAUDE_CODE_VERSION=2.1.330

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        7zip ca-certificates curl ffmpeg jq mkvtoolnix sqlite3 transmission-cli \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL https://claude.ai/install.sh | bash -s "${CLAUDE_CODE_VERSION}" \
    && install -m 755 "$(readlink -f /root/.local/bin/claude)" /usr/local/bin/claude \
    && rm -rf /root/.local /root/.claude /root/.claude.json

COPY --from=ffsubsync /opt/media-doctor/venv /opt/media-doctor/venv
COPY --from=builder /app /app
COPY scripts/media-doctor-queue.py scripts/media-doctor-report.schema.json scripts/media-doctor-watch.sh \
     scripts/media-doctor-worker.sh ./scripts/
COPY .claude/skills/media-doctor ./.claude/skills/media-doctor

ENV MEDIA_ROOT=/media \
    DATA_DIR=/data \
    HOME=/data/media-doctor/home \
    DISABLE_AUTOUPDATER=1

USER app

CMD ["/app/scripts/media-doctor-watch.sh"]


FROM runtime AS api

COPY --from=builder /app /app

USER app

EXPOSE 8000

CMD ["uvicorn", "harvester_api.app:app", "--host", "0.0.0.0", "--port", "8000"]
