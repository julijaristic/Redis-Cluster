import os
from redis.cluster import RedisCluster
from redis.exceptions import RedisClusterException

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "7001"))


def connect_to_cluster() -> RedisCluster:
    print("# Connecting to Redis Cluster...")
    try:
        client = RedisCluster(
            host=REDIS_HOST,
            port=REDIS_PORT,
            decode_responses=True,
            skip_full_coverage_check=True,
        )
        client.ping()
        print("# Connection successful.\n")
        return client
    except RedisClusterException as e:
        print("\nERROR: Could not connect to Redis Cluster.")
        print(f"Details: {e}")
        raise SystemExit(1)


def show_distribution(redis_client: RedisCluster, keys: list[str]) -> None:
    print("# Keys, slots and nodes")

    distribution: dict[str, list[str]] = {}
    for key in keys:
        slot = redis_client.keyslot(key)
        node_info = redis_client.get_node_from_key(key)
        address = f"{node_info.host}:{node_info.port}"
        print(f"- {key}: slot={slot}, node={address}")
        distribution.setdefault(address, []).append(key)

    print("\n# Distribution by node")
    for node, node_keys in distribution.items():
        print(f"- {node} ({len(node_keys)} keys):")
        for key in node_keys:
            print(f"  - {key}")


def string_keys_example(redis_client: RedisCluster) -> list[str]:
    print("# 1. String keys")
    keys = [
        "user:1", "user:2", "user:3",
        "user:4", "user:5",
        "product:1", "product:2", "product:3",
    ]
    values = [
        "Ana Jovanovic", "Marko Petrovic", "Jelena Nikolic",
        "Stefan Ilic", "Milica Djordjevic",
        "Laptop", "Headphones", "Mouse",
    ]

    print("# Writing keys to the cluster...")
    for key, value in zip(keys, values):
        redis_client.set(key, value, ex=300)

    print(f"# Written {len(keys)} keys.\n")
    show_distribution(redis_client, keys)
    return keys


def clear_test_keys(redis_client: RedisCluster) -> None:
    keys = [
        "user:1", "user:2", "user:3",
        "user:4", "user:5",
        "product:1", "product:2", "product:3",
        "city:1", "city:2", "city:3",
        "temperature:new_york", "temperature:london", "temperature:berlin",
        "counter:visits", "list:tasks",
    ]
    for key in keys:
        try:
            redis_client.delete(key)
        except Exception:
            pass

def hash_keys_example(redis_client: RedisCluster) -> list[str]:
    print("\n# 2. Hash keys (cities)")

    cities = {
        "city:1": {"name": "New York", "population": "8400000", "country": "USA"},
        "city:2": {"name": "London", "population": "9000000", "country": "UK"},
        "city:3": {"name": "Berlin", "population": "3700000", "country": "Germany"},
    }

    print("# Writing hash keys...")
    for key, fields in cities.items():
        redis_client.hset(key, mapping=fields)
        redis_client.expire(key, 3000)

    keys = list(cities.keys())
    show_distribution(redis_client, keys)

    print("\n# Reading hash values for 'city:1'")
    city_data = redis_client.hgetall("city:1")
    for field, value in city_data.items():
        print(f"- {field}: {value}")

    return keys


def list_keys_example(redis_client: RedisCluster) -> list[str]:
    print("\n# 3. List keys")

    redis_client.rpush("list:tasks", "Install Docker", "Start Redis Cluster",
                       "Run examples", "Check RedisInsight")
    redis_client.expire("list:tasks", 3000)

    keys = ["list:tasks"]
    show_distribution(redis_client, keys)

    tasks = redis_client.lrange("list:tasks", 0, -1)
    print("\n# Contents of 'list:tasks'")
    for index, task in enumerate(tasks, 1):
        print(f"- {index}. {task}")

    return keys


def show_cluster_info(redis_client: RedisCluster) -> None:
    print("\n# Cluster information (CLUSTER INFO)")

    info = redis_client.cluster_info()
    important_fields = [
        ("cluster_state", "Cluster state"),
        ("cluster_slots_assigned", "Assigned hash slots"),
        ("cluster_known_nodes", "Known nodes"),
        ("cluster_size", "Master node count"),
    ]
    for key, description in important_fields:
        print(f"- {description}: {info.get(key, 'N/A')}")


def main() -> None:
    redis_client = connect_to_cluster()
    clear_test_keys(redis_client)

    all_keys = []
    all_keys += string_keys_example(redis_client)
    all_keys += hash_keys_example(redis_client)
    all_keys += list_keys_example(redis_client)

    print("\n# Total distribution of all keys")
    show_distribution(redis_client, all_keys)

    show_cluster_info(redis_client)

    print("\n# Done. RedisInsight: http://localhost:5540")
    print()


if __name__ == "__main__":
    main()
