import secrets
import os
from datetime import datetime
from redis.cluster import RedisCluster
from redis.exceptions import RedisClusterException

SESSION_TTL = 30  # Short TTL for demonstration purposes.
SESSION_PREFIX = "session"
REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "7001"))


def connect_to_cluster() -> RedisCluster:
    print("# Session management in Redis Cluster")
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


def generate_token() -> str:
    return secrets.token_hex(16)


def create_session(
    redis_client: RedisCluster,
    user_id: int,
    username: str,
    role: str,
) -> str:
    """Create a user session in Redis Cluster and return the session key."""
    token = generate_token()
    session_key = f"{SESSION_PREFIX}:{{{user_id}}}"

    session_data = {
        "token": token,
        "user_id": str(user_id),
        "username": username,
        "role": role,
        "login_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    redis_client.hset(session_key, mapping=session_data)
    redis_client.expire(session_key, SESSION_TTL)

    slot = redis_client.keyslot(session_key)
    node = redis_client.get_node_from_key(session_key)

    print(f"- login: {username} (ID: {user_id})")
    print(f"  key={session_key}, slot={slot}, node={node.host}:{node.port}, ttl={SESSION_TTL}s")
    print(f"  token={token[:16]}...")
    return session_key


def read_session(redis_client: RedisCluster, session_key: str) -> dict | None:
    """Read session data. Return None if the session does not exist or has expired."""
    data = redis_client.hgetall(session_key)
    if not data:
        return None
    return data


def logout_user(redis_client: RedisCluster, session_key: str) -> None:
    """Delete a session from Redis Cluster."""
    deleted = redis_client.delete(session_key)
    if deleted:
        print(f"- logout: session deleted ({session_key})")
    else:
        print(f"- logout: session not found ({session_key})")


def print_session(redis_client: RedisCluster, session_key: str) -> None:
    data = read_session(redis_client, session_key)
    remaining_ttl = redis_client.ttl(session_key)

    if data:
        print(f"\n# Reading session: {session_key}")
        for field, value in data.items():
            print(f"- {field}: {value}")
        print(f"- TTL: {remaining_ttl}s")
    else:
        print(f"\n# Session does not exist or has expired: {session_key}")


def clear_sessions(redis_client: RedisCluster, session_keys: list[str]) -> None:
    for key in session_keys:
        try:
            redis_client.delete(key)
        except Exception:
            pass


def main() -> None:
    redis_client = connect_to_cluster()

    users = [
        (101, "ana.jovanovic", "admin"),
        (102, "marko.petrovic", "user"),
        (103, "jelena.nikolic", "editor"),
    ]

    session_keys = []

    print("# Creating sessions (HSET + EXPIRE)")

    for user_id, username, role in users:
        session_key = create_session(redis_client, user_id, username, role)
        session_keys.append(session_key)
        print()

    print("\n# Reading sessions (HGETALL)")

    for session_key in session_keys:
        print_session(redis_client, session_key)

    print("\n# User logout (DEL)")
    logout_user(redis_client, session_keys[0])

    # Try reading the logged-out user's session.
    print()
    print_session(redis_client, session_keys[0])

    print(f"\n# TTL ({SESSION_TTL}s)")
    print(f"- active sessions expire automatically in {SESSION_TTL} seconds")
    print(f"- run the script again after {SESSION_TTL}s to verify expiration")

    print("\n# Active sessions")
    for session_key in session_keys[1:]:
        remaining_ttl = redis_client.ttl(session_key)
        print(f"- {session_key}: TTL {remaining_ttl}s")

    print("\n# Done. RedisInsight: http://localhost:5540")
    print()


if __name__ == "__main__":
    main()
