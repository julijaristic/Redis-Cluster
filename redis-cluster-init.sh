set -e

echo ""
echo "============================================================"
echo "  Redis Cluster – Inicijalizacija"
echo "============================================================"
echo ""
echo "Cekanje da svi Redis cvorovi budu spremni..."
sleep 5

# Provera da li su kontejneri pokrenuti
for node in redis-node-1 redis-node-2 redis-node-3 redis-node-4 redis-node-5 redis-node-6; do
  if ! docker ps --format '{{.Names}}' | grep -q "^${node}$"; then
    echo "GRESKA: Kontejner ${node} nije pokrenut."
    echo "Pokrenite najpre: docker compose up -d"
    exit 1
  fi
done

echo "Svi cvorovi su pokrenuti."
echo ""
echo "Kreiranje klastera (3 master + 3 replica)..."
echo ""

docker exec redis-node-1 redis-cli --cluster create \
  redis-node-1:7001 \
  redis-node-2:7002 \
  redis-node-3:7003 \
  redis-node-4:7004 \
  redis-node-5:7005 \
  redis-node-6:7006 \
  --cluster-replicas 1 \
  --cluster-yes

echo ""
echo "============================================================"
echo "  Klaster uspesno kreiran!"
echo "============================================================"
echo ""
echo "Provera statusa klastera:"
echo ""
for i in {1..20}; do
  state=$(docker exec redis-node-1 redis-cli -p 7001 cluster info | awk -F: '/cluster_state/ {gsub(/\r/, "", $2); print $2}')
  topology=$(docker exec redis-node-1 redis-cli -p 7001 cluster nodes)
  masters=$(echo "$topology" | awk '$3 ~ /master/ && $3 !~ /fail/ && NF >= 9 {count++} END {print count + 0}')
  replicas=$(echo "$topology" | awk '$3 ~ /slave/ && $3 !~ /fail/ {count++} END {print count + 0}')

  if [ "$state" = "ok" ] && [ "$masters" = "3" ] && [ "$replicas" = "3" ]; then
    break
  fi
  sleep 1
done

docker exec redis-node-1 redis-cli -p 7001 cluster info | grep -E "cluster_state|cluster_slots_assigned|cluster_known_nodes|cluster_size"
echo ""
echo "Topologija klastera:"
echo ""
docker exec redis-node-1 redis-cli -p 7001 cluster nodes
echo ""
echo "RedisInsight dostupan na: http://localhost:5540"
echo ""
