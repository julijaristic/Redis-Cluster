import os
from redis.cluster import RedisCluster
from redis.exceptions import RedisClusterException, ClusterError

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "7001"))


def connect_to_cluster() -> RedisCluster:
    print("# Hash tags and failover in Redis Cluster")
    print("# Connecting to the cluster...")
    try:
        redis_client = RedisCluster(
            host=REDIS_HOST,
            port=REDIS_PORT,
            decode_responses=True,
            skip_full_coverage_check=True,
        )
        redis_client.ping()
        print("# Connection successful.\n")
        return redis_client
    except RedisClusterException as e:
        print(f"\nERROR: {e}")
        print("Start the cluster first: docker compose up -d && bash redis-cluster-init.sh")
        raise SystemExit(1)


def clear_keys(redis_client: RedisCluster) -> None:
    keys = [
        "{user:201}.name", "{user:201}.email", "{user:201}.role",
        "{user:201}.last_login",
        "user:202:name", "user:202:email",
        "user:203:role", "user:203:last_login",
    ]
    for key in keys:
        try:
            redis_client.delete(key)
        except Exception:
            pass


def hash_tags_section(redis_client: RedisCluster) -> None:
    """
    Demonstrates hash tags: keys in the form {user:201}.* go to the same slot.
    Keys without a hash tag are distributed by the whole key value.
    """
    print("# Hash tags: grouping keys into the same slot")

    # Keys with a hash tag: only {user:201} is used for slot calculation.
    keys_with_tag = {
        "{user:201}.name": "Ana Jovanovic",
        "{user:201}.email": "ana@example.com",
        "{user:201}.role": "admin",
        "{user:201}.last_login": "2026-06-28 14:00",
    }

    # Keys without a hash tag: the whole key is used for slot calculation.
    keys_without_tag = {
        "user:202:name": "Marko Petrovic",
        "user:202:email": "marko@example.com",
        "user:203:role": "editor",
        "user:203:last_login": "2026-06-28 10:30",
    }

    for key, value in {**keys_with_tag, **keys_without_tag}.items():
        redis_client.set(key, value, ex=300)

    print("\n# Keys with hash tag {user:201}.*")

    slots_with_tag = set()
    for key in keys_with_tag:
        slot = redis_client.keyslot(key)
        node = redis_client.get_node_from_key(key)
        slots_with_tag.add(slot)
        print(f"- {key}: slot={slot}, node={node.host}:{node.port}")

    if len(slots_with_tag) == 1:
        print(f"# Result: all keys with the tag are on the same slot ({slots_with_tag.pop()}).")
    else:
        print("# Warning: keys are on different slots.")

    print("\n# Keys without hash tag")

    slots_without_tag = set()
    for key in keys_without_tag:
        slot = redis_client.keyslot(key)
        node = redis_client.get_node_from_key(key)
        slots_without_tag.add(slot)
        print(f"- {key}: slot={slot}, node={node.host}:{node.port}")

    if len(slots_without_tag) > 1:
        print(f"# Result: keys without the tag are on {len(slots_without_tag)} different slots.")
    else:
        print("# Keys are accidentally on the same slot.")

    print("# Hash tags enable multi-key commands over related keys.")


def failover_section(redis_client: RedisCluster) -> None:
    """
    Writes test keys, then prints instructions for stopping one master node
    and checking whether data remains available after failover.
    """
    print("\n# Failover: cluster resilience after a node stops")

    # Write test keys before failover.
    redis_client.set("failover:test:1", "value-before-failure", ex=300)
    redis_client.set("failover:test:2", "value-before-failure", ex=300)
    redis_client.set("failover:test:3", "value-before-failure", ex=300)

    node1 = redis_client.get_node_from_key("failover:test:1")
    node2 = redis_client.get_node_from_key("failover:test:2")
    node3 = redis_client.get_node_from_key("failover:test:3")

    print("# Written test keys")
    print(f"- failover:test:1 -> {node1.host}:{node1.port}")
    print(f"- failover:test:2 -> {node2.host}:{node2.port}")
    print(f"- failover:test:3 -> {node3.host}:{node3.port}")

    print("\n# Failover demonstration instructions")
    print("""
1. Open a new terminal.

2. List master nodes:
   docker exec redis-node-1 redis-cli -p 7001 cluster nodes

3. Stop one master node (for example redis-node-1):
   docker stop redis-node-1

4. Wait 5-10 seconds while the cluster detects the failure.

5. Run this script again:
   docker compose --profile tools run --rm python-runner python 03-sessions-hash-tags/hash_tags.py

6. Check the new topology:
   docker exec redis-node-2 redis-cli -p 7002 cluster nodes

7. Start the stopped node again:
   docker start redis-node-1
""")
    check_availability(redis_client)


def check_availability(redis_client: RedisCluster) -> None:
    """Check whether the test keys are still available."""
    print("\n# Data availability check")

    keys = ["failover:test:1", "failover:test:2", "failover:test:3",
            "{user:201}.name", "{user:201}.role"]

    all_ok = True
    for key in keys:
        try:
            value = redis_client.get(key)
            status = "OK" if value else "EMPTY"
            node = redis_client.get_node_from_key(key)
            print(f"- {key}: {status}, node={node.host}:{node.port}")
            if not value:
                all_ok = False
        except (RedisClusterException, ClusterError) as e:
            print(f"- {key}: ERROR ({e})")
            all_ok = False

    if all_ok:
        print("# All keys are available. The cluster is working correctly.")
    else:
        print("# Some keys are unavailable. Failover may still be in progress.")


def show_cluster_topology(redis_client: RedisCluster) -> None:
    print("# Current cluster topology")

    nodes = redis_client.get_nodes()
    master_nodes = [node for node in nodes if node.server_type == "primary"]
    replica_nodes = [node for node in nodes if node.server_type == "replica"]

    print(f"- master nodes ({len(master_nodes)}):")
    for node in master_nodes:
        print(f"  - {node.host}:{node.port}")

    print(f"- replica nodes ({len(replica_nodes)}):")
    for node in replica_nodes:
        print(f"  - {node.host}:{node.port}")


def main() -> None:
    redis_client = connect_to_cluster()
    clear_keys(redis_client)

    show_cluster_topology(redis_client)
    hash_tags_section(redis_client)
    failover_section(redis_client)

    print("\n# Done. RedisInsight: http://localhost:5540")
    print()


if __name__ == "__main__":
    main()
