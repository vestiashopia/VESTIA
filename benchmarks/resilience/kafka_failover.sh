#!/bin/sh
# Test de bascule Kafka : un broker tombe pendant une production continue en acks=all.
# Mesure : messages perdus, erreurs côté producteur, temps de retour à 3 répliques.
# Résultat : benchmarks/results/kafka_failover.json
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
OUT="$HERE/../results/kafka_failover.json"
DC="docker compose -p vestia-failover -f $HERE/docker-compose.failover.yml"
BS="k1:9092,k2:9092,k3:9092"
N=150000
trap '$DC down -v >/dev/null 2>&1' EXIT

$DC up -d >/dev/null 2>&1
echo "Attente des 3 brokers…"
until [ "$($DC exec -T k1 sh -c "zookeeper-shell zk:2181 ls /brokers/ids 2>/dev/null | tail -1")" = "[1, 2, 3]" ]; do sleep 2; done
$DC exec -T k1 kafka-topics --bootstrap-server $BS --create --topic failover --partitions 3 --replication-factor 3 >/dev/null

echo "Production de $N messages (acks=all, idempotent) ; arrêt brutal du broker 2 après 8 s…"
$DC exec -T k1 kafka-producer-perf-test --topic failover --num-records $N --record-size 200 --throughput 5000 \
  --producer-props bootstrap.servers=$BS acks=all enable.idempotence=true > /tmp/vestia-failover-producer.log 2>&1 &
PRODUCER=$!
sleep 8
KILL_AT=$(date +%s)
docker kill vestia-failover-k2-1 >/dev/null
wait $PRODUCER || true
PRODUCER_SUMMARY=$(grep "records sent" /tmp/vestia-failover-producer.log | tail -1)
PRODUCER_ERRORS=$(grep -c "retrying" /tmp/vestia-failover-producer.log || true)
ISR_DURING=$($DC exec -T k1 kafka-topics --bootstrap-server k1:9092,k3:9092 --describe --topic failover | grep -c "Isr: [0-9],[0-9]$" || true)

STORED=$($DC exec -T k1 kafka-run-class kafka.tools.GetOffsetShell --bootstrap-server k1:9092,k3:9092 --topic failover \
  | awk -F: '{s+=$3} END {print s}')

echo "Deux brokers en panne : la production doit être refusée (min.insync.replicas=2)…"
docker kill vestia-failover-k3-1 >/dev/null
if echo probe | $DC exec -T k1 timeout 20 kafka-console-producer --bootstrap-server k1:9092 --topic failover \
     --producer-property acks=all --producer-property delivery.timeout.ms=10000 --producer-property request.timeout.ms=5000 \
     > /tmp/vestia-failover-probe.log 2>&1 && ! grep -q "NOT_ENOUGH_REPLICAS\|NotEnoughReplicas\|TimeoutException" /tmp/vestia-failover-probe.log; then
  REFUSED=false
else
  REFUSED=true
fi

echo "Redémarrage des brokers 2 et 3, attente du retour à 3 répliques…"
$DC start k2 k3 >/dev/null 2>&1
T0=$(date +%s)
until [ "$($DC exec -T k1 kafka-topics --bootstrap-server $BS --describe --topic failover --under-replicated-partitions 2>/dev/null | wc -l | tr -d ' ')" = "0" ]; do sleep 2; done
RECOVERY=$(( $(date +%s) - T0 ))

cat > "$OUT" <<JSON
{
  "brokers": 3,
  "replication_factor": 3,
  "min_insync_replicas": 2,
  "messages_sent": $N,
  "messages_stored": $STORED,
  "messages_lost": $(( N - STORED )),
  "producer_summary": "$PRODUCER_SUMMARY",
  "producer_retry_warnings": $PRODUCER_ERRORS,
  "partitions_with_2_isr_after_kill": $ISR_DURING,
  "writes_refused_with_2_brokers_down": $REFUSED,
  "seconds_to_full_replication_after_restart": $RECOVERY
}
JSON
cat "$OUT"
