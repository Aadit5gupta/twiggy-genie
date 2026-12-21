FROM node:24-bookworm-slim AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    DATABASE_URL=sqlite:////app/state/twiggy.sqlite3
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && adduser --system --group --no-create-home --uid 10001 twiggy \
    && install -d -o twiggy -g twiggy /app/state
COPY backend/ ./backend/
COPY --from=frontend-build /build/dist/ ./frontend/dist/
USER twiggy
EXPOSE 8000

CMD ["sh", "-c", "export GENIE_MCP_URL=\"${GENIE_MCP_URL:-http://127.0.0.1:${PORT:-8000}/mcp}\"; exec uvicorn backend.main:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
