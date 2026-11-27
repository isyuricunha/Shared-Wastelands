#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
image=${1:?image required}
name="sw-ci-$RANDOM-$$"
volume="$name-data"
docker volume create "$volume" >/dev/null
cleanup() {
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker volume rm "$volume" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker run --rm --user 0 --entrypoint chown -v "$volume:/data" "$image" 10001:10001 /data
for n in 1 2; do
  docker run -d --name "$name" --init --cap-drop ALL --security-opt no-new-privileges -p 127.0.0.1::27016/udp -v "$volume:/data" "$image" >/dev/null
  ready=0
  for i in $(seq 1 45); do
    if docker exec "$name" python3 -c "assert any(int(l.split()[1].rsplit(':',1)[1],16)==27016 for l in open('/proc/net/udp').read().splitlines()[1:])" 2>/dev/null; then ready=1; break; fi
    sleep 1
  done
  test "$ready" = 1
  port=$(docker port "$name" 27016/udp | sed 's/.*://')
  bash docker/tests/enet.sh 127.0.0.1 "$port"
  hash=$(docker exec "$name" sha256sum /data/worlds/default/world.txt | cut -d' ' -f1)
  if [ "$n" = 1 ]; then first=$hash; else test "$first" = "$hash"; fi
  docker stop -t 100 "$name" >/dev/null
  test "$(docker inspect -f '{{.State.ExitCode}}' "$name")" = 0
  docker logs "$name" 2>&1 | grep -F "The world has stopped."
  docker rm "$name" >/dev/null
done
echo 'Container restart, UDP transport, and clean shutdown passed.'
