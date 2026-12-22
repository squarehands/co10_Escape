# Runs a built mission on a real Arma 3 dedicated server and checks its log.
# The server is x86-64 only. No game files or credentials are baked in: both
# live in Docker volumes filled by `make server-install`.
FROM --platform=linux/amd64 debian:bookworm-slim
RUN dpkg --add-architecture i386 && apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl python3 \
       lib32gcc-s1 lib32stdc++6 libstdc++6 libcurl4 libssl3 \
    && rm -rf /var/lib/apt/lists/*
RUN mkdir -p /opt/steamcmd \
    && curl -fsSL https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz | tar -xz -C /opt/steamcmd
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
