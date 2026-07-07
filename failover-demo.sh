set -euo pipefail

PORT_TO_CONTAINER_7001="redis-node-1"
PORT_TO_CONTAINER_7002="redis-node-2"
PORT_TO_CONTAINER_7003="redis-node-3"
PORT_TO_CONTAINER_7004="redis-node-4"
PORT_TO_CONTAINER_7005="redis-node-5"
PORT_TO_CONTAINER_7006="redis-node-6"

container_for_port() {
  local port="$1"
  local var="PORT_TO_CONTAINER_${port}"
  echo "${!var}"
}

port_from_address() {
  echo "$1" | sed -E 's/.*:([0-9]+)@.*/\1/'
}

run_cli() {
  local container="$1"
  local port="$2"
  shift 2
  docker exec "$container" redis-cli -p "$port" "$@"
}

choose_alive_cli() {
  for port in 7001 7002 7003 7004 7005 7006; do
    local container
    container="$(container_for_port "$port")"
    if docker ps --format '{{.Names}}' | grep -q "^${container}$"; then
      if run_cli "$container" "$port" ping >/dev/null 2>&1; then
        echo "$container $port"
        return 0
      fi
    fi
  done

  echo "ERROR: No running Redis node is available." >&2
  exit 1
}

print_topology() {
  local container="$1"
  local port="$2"
  run_cli "$container" "$port" cluster nodes \
    | awk '{ printf "%-24s %-18s %-14s %-24s %s\n", $2, $3, $4, $1, $9 }'
}

wait_for_stable_topology() {
  local container="$1"
  local port="$2"

  for _ in {1..30}; do
    local state
    local nodes
    local masters
    local replicas

    state="$(run_cli "$container" "$port" cluster info | awk -F: '/cluster_state/ {gsub(/\r/, "", $2); print $2}')"
    nodes="$(run_cli "$container" "$port" cluster nodes)"
    masters="$(echo "$nodes" | awk '$3 ~ /master/ && $3 !~ /fail/ && NF >= 9 {count++} END {print count + 0}')"
    replicas="$(echo "$nodes" | awk '$3 ~ /slave/ && $3 !~ /fail/ {count++} END {print count + 0}')"

    if [ "$state" = "ok" ] && [ "$masters" = "3" ] && [ "$replicas" = "3" ]; then
      return 0
    fi

    sleep 1
  done

  echo "ERROR: Cluster topology did not stabilize as 3 masters + 3 replicas." >&2
  echo "Current topology:" >&2
  print_topology "$container" "$port" >&2
  return 1
}

read -r CLI_CONTAINER CLI_PORT <<< "$(choose_alive_cli)"

state="$(run_cli "$CLI_CONTAINER" "$CLI_PORT" cluster info | awk -F: '/cluster_state/ {gsub(/\r/, "", $2); print $2}')"
if [ "$state" != "ok" ]; then
  echo "ERROR: Cluster state is '$state', expected 'ok'."
  echo "Run a clean setup first:"
  echo "  docker compose down -v"
  echo "  docker compose up -d"
  echo "  bash redis-cluster-init.sh"
  exit 1
fi

echo "# Waiting for stable topology (3 masters + 3 replicas)..."
wait_for_stable_topology "$CLI_CONTAINER" "$CLI_PORT"

nodes_before="$(run_cli "$CLI_CONTAINER" "$CLI_PORT" cluster nodes)"

# Prefer redis-node-1 if it is currently a master with a replica, otherwise pick any master with a replica.
target_master_line="$(
  echo "$nodes_before" | awk '
    BEGIN { preferred = ""; fallback = "" }
    $3 ~ /master/ && $3 !~ /fail/ && NF >= 9 {
      master_id = $1
      has_replica = 0
      for (i = 1; i <= NR_ALL; i++) {}
    }
  ' 2>/dev/null || true
)"

target_master_line="$(
  echo "$nodes_before" | awk '
    $3 ~ /slave/ { replica_for[$4] = 1 }
    { lines[NR] = $0; ids[NR] = $1; flags[NR] = $3; addr[NR] = $2; fields[NR] = NF }
    END {
      for (i = 1; i <= NR; i++) {
        if (flags[i] ~ /master/ && flags[i] !~ /fail/ && fields[i] >= 9 && replica_for[ids[i]]) {
          if (addr[i] ~ /:7001@/) {
            print lines[i]
            exit
          }
          if (!fallback) fallback = lines[i]
        }
      }
      if (fallback) print fallback
    }
  '
)"

if [ -z "$target_master_line" ]; then
  echo "ERROR: Could not find a master node with a replica."
  echo "Current topology:"
  print_topology "$CLI_CONTAINER" "$CLI_PORT"
  exit 1
fi

target_master_id="$(echo "$target_master_line" | awk '{print $1}')"
target_master_addr="$(echo "$target_master_line" | awk '{print $2}')"
target_master_port="$(port_from_address "$target_master_addr")"
target_master_container="$(container_for_port "$target_master_port")"

replica_line="$(
  echo "$nodes_before" | awk -v master_id="$target_master_id" '$3 ~ /slave/ && $4 == master_id { print; exit }'
)"
promoted_replica_id="$(echo "$replica_line" | awk '{print $1}')"
promoted_replica_addr_before="$(echo "$replica_line" | awk '{print $2}')"
promoted_replica_port="$(port_from_address "$promoted_replica_addr_before")"
promoted_replica_container="$(container_for_port "$promoted_replica_port")"

echo "# BEFORE failover"
echo "# Target master: ${target_master_container} (${target_master_addr})"
echo "# Its replica   : ${promoted_replica_container} (${promoted_replica_addr_before})"
echo ""
print_topology "$CLI_CONTAINER" "$CLI_PORT"

echo ""
echo "# Stopping target master: ${target_master_container}"
docker stop "$target_master_container" >/dev/null

# After stopping the target, use a live node that is not the stopped container.
read -r CLI_CONTAINER CLI_PORT <<< "$(choose_alive_cli)"

echo "# Waiting for replica promotion..."
promoted="no"
for _ in {1..30}; do
  sleep 2
  nodes_after="$(run_cli "$CLI_CONTAINER" "$CLI_PORT" cluster nodes)"
  promoted_line="$(echo "$nodes_after" | awk -v replica_id="$promoted_replica_id" '$1 == replica_id && $3 ~ /master/ && $3 !~ /fail/ { print; exit }')"
  cluster_state="$(run_cli "$CLI_CONTAINER" "$CLI_PORT" cluster info | awk -F: '/cluster_state/ {gsub(/\r/, "", $2); print $2}')"

  if [ -n "$promoted_line" ] && [ "$cluster_state" = "ok" ]; then
    promoted="yes"
    break
  fi
done

print_topology "$CLI_CONTAINER" "$CLI_PORT"

if [ "$promoted" = "yes" ]; then
  echo "# SUCCESS: Replica was promoted to master."
else
  echo "# WARNING: Replica promotion was not observed within the timeout."
  echo "# Wait a few more seconds and run:"
  echo "#   docker exec ${CLI_CONTAINER} redis-cli -p ${CLI_PORT} cluster nodes"
fi


