#!/bin/sh
# Initialisation sécurisée du Lakehouse (exécuté par le service minio-init, idempotent).
#   - 4 buckets (bronze, silver, gold, platinum)
#   - chiffrement au repos SSE-S3 par défaut sur chaque bucket (clé KMS MINIO_KMS_SECRET_KEY)
#   - comptes de service à moindre privilège :
#       spark-writer      lecture/écriture des 4 zones, aucun droit d'administration
#       dashboard-reader  lecture seule de gold/platinum (+ liste des zones pour les statistiques)
#   - rétention RGPD : les événements bruts de Bronze expirent après LAKEHOUSE_BRONZE_RETENTION_DAYS
#     (les checkpoints Spark, sous _checkpoints/, ne sont jamais expirés)
set -e

# « live » ne suffit pas : l'image Bitnami répond pendant sa phase d'initialisation,
# avant que le compte root soit actif. On attend qu'une commande d'administration passe.
until mc alias set vestia http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null 2>&1 \
      && mc admin info vestia >/dev/null 2>&1; do
  echo 'Waiting for MinIO...'; sleep 2
done

# L'image Bitnami redémarre MinIO pendant son initialisation : toutes les étapes sont
# idempotentes, on rejoue donc la configuration complète jusqu'à ce qu'elle passe d'un bloc.
configure() {
  set -e
  for bucket in bronze silver gold platinum; do
    mc mb --ignore-existing "vestia/$bucket"
    mc anonymous set none "vestia/$bucket"
    mc encrypt set sse-s3 "vestia/$bucket"
  done

  mc admin policy create vestia spark-writer /policies/spark-writer.json
  mc admin policy create vestia dashboard-reader /policies/dashboard-reader.json

  mc admin user add vestia "$LAKEHOUSE_SPARK_ACCESS_KEY" "$LAKEHOUSE_SPARK_SECRET_KEY"
  mc admin user add vestia "$LAKEHOUSE_DASHBOARD_ACCESS_KEY" "$LAKEHOUSE_DASHBOARD_SECRET_KEY"
  mc admin policy attach vestia spark-writer --user "$LAKEHOUSE_SPARK_ACCESS_KEY" 2>/dev/null || true
  mc admin policy attach vestia dashboard-reader --user "$LAKEHOUSE_DASHBOARD_ACCESS_KEY" 2>/dev/null || true

  DAYS="${LAKEHOUSE_BRONZE_RETENTION_DAYS:-365}"
  for prefix in orders/ clicks/ payments/ stock/ notifications/ catalog/; do
    if ! mc ilm rule ls vestia/bronze --json 2>/dev/null | grep -q "\"Prefix\":\"$prefix\""; then
      mc ilm rule add vestia/bronze --prefix "$prefix" --expire-days "$DAYS" >/dev/null
    fi
  done
}

# (configure) est lancé comme commande autonome : dans un « if », le shell ignorerait set -e
set +e
for attempt in 1 2 3 4 5 6 7 8 9 10; do
  (configure)
  if [ $? -eq 0 ]; then break; fi
  if [ "$attempt" = 10 ]; then echo 'Configuration du Lakehouse impossible'; exit 1; fi
  echo "Configuration interrompue (MinIO redémarre ?), nouvel essai $attempt/10…"; sleep 3
  until mc admin info vestia >/dev/null 2>&1; do sleep 2; done
done

set -e
echo 'Lakehouse prêt :'
mc ls vestia
mc encrypt info vestia/bronze
