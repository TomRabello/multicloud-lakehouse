FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-17-jre-headless \
 && rm -rf /var/lib/apt/lists/*

ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 \
    PYTHONUNBUFFERED=1 \
    CLOUD=local \
    LAKEHOUSE_ROOT=/app/data/lakehouse

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

RUN useradd --create-home lakehouse && mkdir -p /app/data && chown lakehouse /app/data
USER lakehouse

ENTRYPOINT ["lakehouse"]
CMD ["all"]
