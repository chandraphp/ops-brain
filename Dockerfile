FROM python:3.12-slim

LABEL org.opencontainers.image.title="ops-brain" \
      org.opencontainers.image.description="SRE AI investigation engine" \
      org.opencontainers.image.version="1.0.0"

WORKDIR /app

# Install build deps, then remove them to keep the image small
RUN apt-get update && apt-get install -y --no-install-recommends gcc && \
    rm -rf /var/lib/apt/lists/*

# Install bedrock-core first (separate layer — changes less often)
RUN pip install --no-cache-dir "bedrock-core>=0.2.0"

# Copy and install ops-brain
COPY pyproject.toml README.md ./
COPY app/ ./app/
RUN pip install --no-cache-dir -e ".[api]"

# Non-root user for security
RUN useradd --create-home --shell /bin/bash opsbrain
USER opsbrain

# Health check — pings the /health endpoint
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

EXPOSE 8000

CMD ["uvicorn", "ops_brain.api:app", "--host", "0.0.0.0", "--port", "8000"]
