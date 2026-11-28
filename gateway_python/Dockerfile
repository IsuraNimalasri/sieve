# Stage 1: Build virtual environment with uv
FROM ghcr.io/astral-sh/uv:debian-slim AS builder
WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# Install third-party dependencies first for Docker layer caching
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-install-project --no-dev

# Copy application source and install the local package
COPY src ./src
RUN uv sync --frozen --no-dev

# Stage 2: Minimal production runtime
FROM debian:bookworm-slim
WORKDIR /app

RUN groupadd --system --gid 1001 appgroup && \
    useradd --system --uid 1001 --gid appgroup --create-home appuser

# Copy uv binary, managed Python runtime, virtual environment, and source
COPY --from=builder /usr/local/bin/uv /usr/local/bin/uv
COPY --from=builder --chown=appuser:appgroup /root/.local/share/uv /home/appuser/.local/share/uv
COPY --from=builder --chown=appuser:appgroup /app/.venv /app/.venv
COPY --from=builder --chown=appuser:appgroup /app/pyproject.toml /app/uv.lock /app/.python-version /app/
COPY --from=builder --chown=appuser:appgroup /app/src /app/src

ENV PATH="/app/.venv/bin:$PATH" \
    UV_PYTHON_INSTALL_DIR="/home/appuser/.local/share/uv/python" \
    GATEWAY_HOST="0.0.0.0" \
    GATEWAY_PORT="8030"

USER appuser

EXPOSE 8030
CMD ["uv", "run", "--frozen", "--offline", "--no-dev", "python", "-m", "gateway_python.main"]