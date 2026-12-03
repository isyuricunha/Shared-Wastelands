#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p docker/vendor
curl --fail --location --retry 3 -o docker/vendor/SharedWastelandsServer.exe https://github.com/isyuricunha/Shared-Wastelands/releases/download/upstream-server-0.4.6/SharedWastelandsServer.exe
echo '34029db4f23149b4ea46527f4e502f54e9020b6c548c0caa417275292b3b05d0  docker/vendor/SharedWastelandsServer.exe' | sha256sum -c -
