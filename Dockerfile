# Stage 1: Dependency resolution
FROM astral/uv:python3.13-bookworm-slim AS uv
WORKDIR /swi
COPY pyproject.toml uv.lock ./
# Export the locked, hashed set: the image installs exactly what uv.lock pins.
RUN uv export --frozen --no-dev --no-emit-project -o requirements.txt

# Stage 2: Build stage
FROM python:3.13-slim AS builder
WORKDIR /swi
COPY --from=uv /swi/requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

# Stage 3: Runtime, on the shared cron base image (swi-cron-base). It provides the unprivileged
# swi user (uid/gid 9001, shared with the other SWI images that use the same volumes), /swi, the
# run lock, the entrypoint and the healthcheck; see https://github.com/svalbard-watch/swi-cron-base
# Its tag must match the Python version of the builder stage above.
FROM ghcr.io/svalbard-watch/swi-cron-base:1.0.3-py3.13

# System packages need root; the base image ends with USER swi.
USER root
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    libgdal-dev \
    libproj-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy only the installed dependencies and your application code
COPY --from=builder /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
# The job never installs packages at runtime: remove the pip, setuptools and wheel that came with
# the builder's site-packages (and pip's vendored copies of urllib3, msgpack, certifi, ...), so
# they are neither exposed nor flagged by image scanners. The base image has none of them.
RUN python -m pip uninstall -y pip setuptools wheel 2>/dev/null || true

# The job downloads into ./temp and writes into the forecast volume. Create both mount points
# owned by the job user: an empty named volume inherits the ownership of the directory it is
# mounted on, so a fresh volume is writable without any runtime chown. With volumes on both and
# a tmpfs on /tmp, the container runs with a read-only root filesystem.
RUN mkdir -p /swi/data/forecast /swi/temp \
    && chown -R swi:swi /swi/data /swi/temp

# Copy application code (stays owned by root: the job can create files here, not edit code)
COPY . .

# run-cron (from the base image) runs this once per start, one run at a time.
ENV SWI_CRON_COMMAND="python /swi/main.py"

USER swi
