FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    git=1:2.* \
    ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git init /app \
 && git -C /app remote add origin https://github.com/pallets/click.git \
 && git -C /app fetch --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
 && git -C /app checkout --detach FETCH_HEAD \
 && git -C /app tag -l | xargs -r git -C /app tag -d \
 && git -C /app remote remove origin \
 && git -C /app config user.email "factory@innodata.local" \
 && git -C /app config user.name "Task Factory"

RUN pip install --no-cache-dir -e . \
 && pip install --no-cache-dir pytest==8.4.2
