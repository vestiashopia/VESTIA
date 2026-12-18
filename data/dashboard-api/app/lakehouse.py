"""
Client MinIO pour lire les données du Lakehouse.
Lecture seule — le Dashboard ne modifie jamais les données.
"""

import io
import json
from minio import Minio
from app.config import settings


def get_minio_client() -> Minio:
    return Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE,
    )


def list_zone_objects(zone: str, prefix: str = "") -> list[dict]:
    """Liste les objets dans une zone du lakehouse (bronze, silver, gold, platinum)."""
    client = get_minio_client()
    objects = client.list_objects(zone, prefix=prefix, recursive=True)
    return [
        {
            "name": obj.object_name,
            "size": obj.size,
            "last_modified": obj.last_modified.isoformat() if obj.last_modified else None,
        }
        for obj in objects
    ]


def read_json_object(zone: str, key: str) -> dict:
    """Lit un objet JSON depuis une zone du lakehouse."""
    client = get_minio_client()
    response = client.get_object(zone, key)
    data = json.loads(response.read().decode("utf-8"))
    response.close()
    response.release_conn()
    return data


def get_zone_stats(zone: str) -> dict:
    """Statistiques d'une zone : nombre d'objets et taille totale."""
    client = get_minio_client()
    objects = list(client.list_objects(zone, recursive=True))
    total_size = sum(obj.size for obj in objects)
    return {
        "zone": zone,
        "object_count": len(objects),
        "total_size_bytes": total_size,
        "total_size_mb": round(total_size / (1024 * 1024), 2),
    }


def read_gold_table(name: str, zone: str = "gold") -> list[dict]:
    """Lit une table écrite par Spark (dossier de fichiers JSON Lines : part-*.json)
    dans la zone Gold (streaming) ou Platinum (batch quotidien).

    Renvoie [] si la table n'existe pas encore (aucun événement reçu).
    """
    client = get_minio_client()
    rows: list[dict] = []
    for obj in client.list_objects(zone, prefix=f"{name}/", recursive=True):
        key = obj.object_name
        if not key.endswith(".json") or "/_" in key or "/." in key:
            continue
        response = client.get_object(zone, key)
        try:
            for line in response.read().decode("utf-8").splitlines():
                if line.strip():
                    rows.append(json.loads(line))
        finally:
            response.close()
            response.release_conn()
    return rows
