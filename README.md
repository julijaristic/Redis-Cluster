# Distribuirano keširanje podataka u Redis Cluster-u

Repozitorijum sadrži tri praktična primera implementacije Redis Cluster-a, koji prate seminarski rad na temu **„Distribuirano keširanje podataka u Redis Cluster-u"**.

Svi primeri koriste **Docker + Docker Compose** za pokretanje Redis Cluster-a. Jedini preduslov je instaliran Docker Desktop – Redis se ne instalira lokalno.

---

## Sadržaj

| Folder | Tema | Šta se demonstrira |
|---|---|---|
| [`01-cluster-basics/`](01-cluster-basics/) | Osnovne operacije i distribucija ključeva | Shardovanje, hash slotovi, `CLUSTER KEYSLOT` |
| [`02-simple-cache/`](02-simple-cache/) | Keširanje podataka sa TTL-om | Cache-aside obrazac, TTL, merenje performansi |
| [`03-sessions-hash-tags/`](03-sessions-hash-tags/) | Sesije i hash tagovi + failover | `HSET/EXPIRE/DEL`, hash tagovi, otpornost na pad čvora |

---

## Preduslovi

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (uključuje Docker Compose v2)
- Nije potrebna lokalna Python instalacija za pokretanje primera; Python se pokreće kroz Docker servis `python-runner`

---

## Brzi start

### Korak 1 – Kloniranje repozitorijuma

```bash
git clone <url-repozitorijuma>
cd redis
```

### Korak 2 – Pokretanje Redis Cluster-a

```bash
docker compose up -d
```

Sačekati nekoliko sekundi dok se svi kontejneri pokrenu.

### Korak 3 – Inicijalizacija klastera

```bash
bash redis-cluster-init.sh
```

Skripta će automatski:
- Proveriti da su svi čvorovi pokrenuti
- Kreirati klaster sa 3 master i 3 replica čvora
- Prikazati status i topologiju klastera

### Korak 4 – Pokretanje primera

Svaki primer se pokreće iz svog foldera:

```bash
# Primer 1
docker compose --profile tools run --rm python-runner python 01-cluster-basics/cluster_basics.py

# Primer 2
docker compose --profile tools run --rm python-runner python 02-simple-cache/simple_cache.py

# Primer 3 – sesije
docker compose --profile tools run --rm python-runner python 03-sessions-hash-tags/sessions.py

# Primer 3 – hash tagovi
docker compose --profile tools run --rm python-runner python 03-sessions-hash-tags/hash_tags.py
```

### Korak 5 – Zaustavljanje

```bash
docker compose down
```

---

## Arhitektura Redis Cluster-a

```
┌─────────────────────────────────────────────────────┐
│                   Redis Cluster                     │
│                                                     │
│  Master 1 (7001)    Master 2 (7002)    Master 3 (7003)  │
│  Slotovi 0-5460    Slotovi 5461-10922  Slotovi 10923-16383 │
│       │                  │                  │        │
│  Replica (7004)    Replica (7005)    Replica (7006)  │
└─────────────────────────────────────────────────────┘
```

Svaki master čvor čuva otprilike 1/3 od ukupnih 16 384 hash slotova. Svaki master ima jednu replica koja preuzima ulogu mastera u slučaju pada.

---

## Korisne Redis CLI komande

```bash
# Provera statusa klastera
docker exec redis-node-1 redis-cli -p 7001 cluster info

# Pregled svih čvorova
docker exec redis-node-1 redis-cli -p 7001 cluster nodes

# Hash slot za određeni ključ
docker exec redis-node-1 redis-cli -p 7001 cluster keyslot ime_kljuca

# Listanje svih ključeva
docker exec redis-node-1 redis-cli -p 7001 keys "*"

# Brisanje svih ključeva (pažnja: briše sve podatke)
docker exec redis-node-1 redis-cli -p 7001 flushall
```

---

## RedisInsight

RedisInsight je grafički alat za pregled i upravljanje Redis instancama.

Nakon pokretanja klastera, RedisInsight je dostupan na:

```
http://localhost:5540
```

**Podešavanje konekcije u RedisInsight-u:**
1. Otvoriti `http://localhost:5540`
2. Kliknuti „Add Redis Database"
3. Host: `redis-node-1`, Port: `7001`
4. Kliknuti „Add Database"

RedisInsight će automatski prepoznati klaster topologiju.

---

## Struktura repozitorijuma

```
redis/
├── README.md                       ← Ovaj fajl
├── docker-compose.yml              ← Redis Cluster (6 čvorova) + RedisInsight
├── redis-cluster-init.sh           ← Skript za inicijalizaciju klastera
├── requirements.txt                ← Python zavisnosti (redis-py)
│
├── 01-cluster-basics/
│   ├── README.md                   ← Uputstvo za Primer 1
│   └── cluster_basics.py           ← Primer 1: distribucija ključeva
│
├── 02-simple-cache/
│   ├── README.md                   ← Uputstvo za Primer 2
│   └── simple_cache.py             ← Primer 2: keširanje sa TTL-om
│
└── 03-sessions-hash-tags/
    ├── README.md                   ← Uputstvo za Primer 3
    ├── sessions.py                 ← Primer 3a: sesije (HSET/EXPIRE/DEL)
    └── hash_tags.py                ← Primer 3b: hash tagovi + failover
```

---

## Referenca

Seminarski rad: **„Distribuirano keširanje podataka u Redis Cluster-u"**

Zvanična Redis dokumentacija: https://redis.io/docs/
