import time
import json
import os
from redis.cluster import RedisCluster
from redis.exceptions import RedisClusterException

TTL_SECONDS = 1000  # Short TTL for demonstration purposes.
REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "7001"))

# Data loaded from the source. This replaces a real slow database/API call.
SOURCE_DATA = {
    "report:2024-Q1": {
        "quarter": "Q1 2024",
        "revenue": 1_250_000,
        "costs": 890_000,
        "profit": 360_000,
        "currency": "RSD",
    },
    "report:2024-Q2": {
        "quarter": "Q2 2024",
        "revenue": 1_480_000,
        "costs": 920_000,
        "profit": 560_000,
        "currency": "RSD",
    },
    "report:2024-Q3": {
        "quarter": "Q3 2024",
        "revenue": 1_670_000,
        "costs": 1_010_000,
        "profit": 660_000,
        "currency": "RSD",
    },
}


def connect_to_cluster() -> RedisCluster:
    print("# Cache-Aside pattern with Redis Cluster")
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


def load_from_source(key: str) -> dict:
    """
    Simulates a slow data source (for example a database or external API).
    The one-second delay makes the cache benefit visible.
    """
    time.sleep(1)
    return SOURCE_DATA.get(key, {})


def get_or_cache(redis_client: RedisCluster, key: str) -> tuple[dict, bool]:
    """
    Cache-Aside logic:
    1. Check Redis. If the key exists, return it (cache hit).
    2. If it does not exist, load from source, save to Redis, return it (cache miss).

    Returns: (data, is_cache_hit)
    """
    cached_value = redis_client.get(key)
    if cached_value is not None:
        return json.loads(cached_value), True

    data = load_from_source(key)
    redis_client.set(key, json.dumps(data, ensure_ascii=False), ex=TTL_SECONDS)
    return data, False


def print_result(key: str, data: dict, hit: bool, duration_ms: float) -> None:
    status = "HIT" if hit else "MISS"
    print(f"- {key}: {status}, {duration_ms:.1f} ms")
    if data:
        print(f"  quarter={data.get('quarter')}, "
              f"profit={data.get('profit'):,} {data.get('currency')}")


def print_ttl(redis_client: RedisCluster, key: str) -> None:
    remaining = redis_client.ttl(key)
    print(f"- {key}: TTL {remaining}s")


def clear_keys(redis_client: RedisCluster) -> None:
    for key in SOURCE_DATA:
        try:
            redis_client.delete(key)
        except Exception:
            pass


def main() -> None:
    redis_client = connect_to_cluster()
    clear_keys(redis_client)

    keys = list(SOURCE_DATA.keys())
    results = {"hit": [], "miss": []}

    print("# Phase 1: first read (expected MISS)")

    for key in keys:
        start = time.perf_counter()
        data, hit = get_or_cache(redis_client, key)
        duration_ms = (time.perf_counter() - start) * 1000
        print_result(key, data, hit, duration_ms)
        results["miss"].append(duration_ms)

    print("\n# Phase 2: repeat the same reads (expected HIT)")

    for key in keys:
        start = time.perf_counter()
        data, hit = get_or_cache(redis_client, key)
        duration_ms = (time.perf_counter() - start) * 1000
        print_result(key, data, hit, duration_ms)
        results["hit"].append(duration_ms)

    print("\n# Key TTL values")
    for key in keys:
        print_ttl(redis_client, key)

    average_miss = sum(results["miss"]) / len(results["miss"])
    average_hit = sum(results["hit"]) / len(results["hit"])
    speedup = average_miss / average_hit if average_hit > 0 else 0

    print("\n# Result")
    print(f"- average MISS: {average_miss:.1f} ms")
    print(f"- average HIT : {average_hit:.1f} ms")
    print(f"- speedup     : {speedup:.0f}x")

    print(f"\n# Keys in Redis Cluster (TTL = {TTL_SECONDS}s)")
    for key in keys:
        slot = redis_client.keyslot(key)
        node = redis_client.get_node_from_key(key)
        print(f"- {key}: slot={slot}, node={node.host}:{node.port}")

    print("\n# RedisInsight: http://localhost:5540")
    print()


if __name__ == "__main__":
    main()
