#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
enet=src/coop-plugin/third_party/enet
cc -O2 -DHAS_FCNTL -DHAS_POLL -DHAS_INET_PTON -DHAS_INET_NTOP -DHAS_MSGHDR_FLAGS -DHAS_SOCKLEN_T -DHAS_GETADDRINFO -DHAS_GETNAMEINFO -I "$enet/include" docker/tests/enet-probe.c "$enet"/{callbacks,compress,host,list,packet,peer,protocol,unix}.c -o "$out/probe"
"$out/probe" "$@"
