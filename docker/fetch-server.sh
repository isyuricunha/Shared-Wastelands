#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p docker/vendor
curl --fail --location --retry 3 -o docker/vendor/SharedWastelandsServer.exe https://github.com/isyuricunha/Shared-Wastelands/releases/download/docker-v0.4.5/SharedWastelandsServer.exe
echo 'c4ca86fa9f6cb51c9a2493ddba6f3e557aa96e5b0eefa4249e0025f8d64151df  docker/vendor/SharedWastelandsServer.exe' | sha256sum -c -
