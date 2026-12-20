#!/usr/bin/env bash
# Linux host with a local Docker daemon. Never publish the database port.
set -euo pipefail
image=${1:?expected a built runner image}
candidate=${2:-v2}
out=${3:-reports-ci}
case "$candidate" in v2|rename) ;; *) echo "Unknown candidate" >&2; exit 2 ;; esac
mkdir -p "$out"/{sqlite,postgres}
out=$(cd "$out" && pwd)
network=$(docker network create --internal "revertdrill-$(cat /proc/sys/kernel/random/uuid)")
db=
cleanup() {
    if [[ -n "$db" ]]; then docker rm -fv "$db" >/dev/null; fi
    docker network rm "$network" >/dev/null
}
trap cleanup EXIT
export POSTGRES_PASSWORD
POSTGRES_PASSWORD=$(cat /proc/sys/kernel/random/uuid)
export PGPASSWORD="$POSTGRES_PASSWORD"
db=$(docker run -d --network "$network" --network-alias orders-db \
    -e POSTGRES_PASSWORD -e POSTGRES_DB=drill --tmpfs /var/lib/postgresql/data postgres:16)
for attempt in {1..60}; do
    if docker exec "$db" pg_isready -h 127.0.0.1 -U postgres -d drill >/dev/null; then break; fi
    if [[ "$attempt" == 60 ]]; then docker logs "$db"; exit 2; fi
    sleep 1
done
pg=(--network "$network" -e PGHOST=orders-db -e PGUSER=postgres -e PGDATABASE=drill -e PGPASSWORD)
docker run --rm "${pg[@]}" -e REVERTDRILL_TEST_POSTGRES=1 --entrypoint python \
    "$image" -m unittest discover -s tests -v

# Collect evidence for both engines even when the first check blocks.
status=0
for engine in sqlite postgres; do
    args=(--network none)
    if [[ "$engine" == postgres ]]; then args=("${pg[@]}"); fi
    docker run --rm "${args[@]}" --user "$(id -u):$(id -g)" \
        -v "$out/$engine:/app/reports" "$image" check --candidate "$candidate" --engine "$engine" || status=$?
done
exit "$status"
