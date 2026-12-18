#!/bin/sh
# Planificateur du job batch : une exécution au démarrage (après BATCH_INITIAL_DELAY_SECONDS,
# le temps que le streaming alimente Bronze), puis toutes les BATCH_INTERVAL_SECONDS (24 h).
# Un échec est journalisé et le job sera relancé au créneau suivant : le batch ne bloque jamais
# le reste de la plateforme.
set -u
INTERVAL="${BATCH_INTERVAL_SECONDS:-86400}"
sleep "${BATCH_INITIAL_DELAY_SECONDS:-300}"
while true; do
  echo "[scheduler] $(date -u +%FT%TZ) lancement de batch_daily.py"
  if spark-submit "$@" /opt/spark-jobs/batch_daily.py; then
    echo "[scheduler] $(date -u +%FT%TZ) succès"
  else
    echo "[scheduler] $(date -u +%FT%TZ) échec (code $?) : nouvel essai au prochain créneau"
  fi
  sleep "$INTERVAL"
done
