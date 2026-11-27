#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
for module in clockmath storemeta cfgtext writerladder addrtable sigtable steamprobe; do
  g++ -std=c++11 -O2 -c "src/common/$module.cpp" -o "$out/$module.o"
done
g++ -std=c++11 -O2 -I src/common docker/tests/core.cpp "$out/storemeta.o" -o "$out/core"
"$out/core"
