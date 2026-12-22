FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --extra anthropic && useradd --system tieback
USER tieback
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["tieback", "serve", "--host", "0.0.0.0"]
