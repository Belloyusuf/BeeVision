# =============================================================================
# BeeVision — Application Dockerfile
# Multi-stage build: builder installs dependencies, runtime is lean.
# Runs as non-root user. No secrets baked into the image.
# =============================================================================

# -----------------------------------------------------------------------------
# Stage 1 — builder: install Python dependencies into a venv
# -----------------------------------------------------------------------------
FROM python:3.11-slim AS builder

# System dependencies needed to build Python packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Create a virtual environment so we can copy it cleanly to the runtime stage
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy and install Python requirements
# Production requirements are installed; development extras are added locally
# via docker-compose volume mounts of the requirements directory.
COPY requirements/base.txt requirements/base.txt
COPY requirements/production.txt requirements/production.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements/production.txt


# -----------------------------------------------------------------------------
# Stage 2 — runtime: lean image, non-root user, no build tools
# -----------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

LABEL maintainer="Beesolvix Consulting & Solutions <dev@beesolvix.com>"
LABEL description="BeeVision AI-Powered CCTV Intelligence Platform"

# GDAL and PostgreSQL client libs needed at runtime (GeoDjango + psycopg2)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libgdal32 \
    binutils \
    libproj-dev \
    gdal-bin \
    && rm -rf /var/lib/apt/lists/*

# Copy the venv from the builder stage
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Non-root user for the application process
RUN groupadd --gid 1001 beevision \
    && useradd --uid 1001 --gid beevision --no-create-home --shell /bin/false beevision

# Application directory
WORKDIR /app

# Copy project source (respects .dockerignore)
COPY . .

# Ensure manage.py is executable
RUN chmod +x manage.py

# Static files directory (writable for collectstatic)
RUN mkdir -p /app/staticfiles /app/media \
    && chown -R beevision:beevision /app

# Switch to non-root user
USER beevision

# Expose Gunicorn port (Nginx proxies to this)
EXPOSE 8000

# Default command — overridden by docker-compose for dev, celery, etc.
CMD ["gunicorn", \
     "beevision.config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "4", \
     "--worker-class", "sync", \
     "--timeout", "60", \
     "--access-logfile", "-", \
     "--error-logfile", "-", \
     "--log-level", "info"]
