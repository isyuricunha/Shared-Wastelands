FROM ubuntu:26.04 AS rules-builder
RUN apt-get update && apt-get install -y --no-install-recommends g++ && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY src/common/ src/common/
COPY docker/rules-config.cpp .
RUN g++ -std=c++17 -O2 -s -I src/common rules-config.cpp src/common/clockmath.cpp -o /rules-config

FROM ubuntu:26.04
ARG PACKAGE_VERSION=0.4.5
ARG SERVER_SHA256=c4ca86fa9f6cb51c9a2493ddba6f3e557aa96e5b0eefa4249e0025f8d64151df
LABEL org.opencontainers.image.source="https://github.com/isyuricunha/Shared-Wastelands" \
      org.opencontainers.image.version="${PACKAGE_VERSION}" \
      org.shared-wastelands.upstream.version="0.4.5" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.description="Shared Wastelands dedicated server (Wine runtime)"
RUN apt-get update && apt-get install -y --no-install-recommends wine wine64 python3 ca-certificates && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 sw && useradd -u 10001 -g 10001 -m -s /usr/sbin/nologin sw \
    && mkdir -p /opt/shared-wastelands /data && chown sw:sw /data
COPY docker/vendor/SharedWastelandsServer.exe /opt/shared-wastelands/
RUN echo "$SERVER_SHA256  /opt/shared-wastelands/SharedWastelandsServer.exe" | sha256sum -c -
COPY LICENSE /opt/shared-wastelands/LICENSE
COPY src/coop-plugin/third_party/enet/LICENSE /opt/shared-wastelands/ENet-LICENSE
COPY docker/entrypoint.py docker/world_config.py /opt/shared-wastelands/
COPY --from=rules-builder /rules-config /opt/shared-wastelands/rules-config
ENV WINEPREFIX=/home/sw/.wine WINEARCH=win64 WINEDEBUG=-all WINEDLLOVERRIDES=mscoree,mshtml= SERVER_PORT=27016 WORLD_NAME=default MAX_CONNECTED=16 PYTHONUNBUFFERED=1
USER sw
WORKDIR /data
EXPOSE 27016/udp
STOPSIGNAL SIGTERM
ENTRYPOINT ["python3","/opt/shared-wastelands/entrypoint.py"]
