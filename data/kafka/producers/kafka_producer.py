"""
Module producteur Kafka réutilisable par tous les microservices.
Chaque service importe ce module pour publier ses événements.

Usage dans orders-service :
    from kafka_producer import publish_event
    await publish_event("orders", "ORDER_CREATED", {"order_id": 1, "total": 25900})
"""

import json
import uuid
from datetime import datetime, timezone

from aiokafka import AIOKafkaProducer

from event_schema import TOPICS

_producer: AIOKafkaProducer | None = None


async def get_producer(bootstrap_servers: str = "localhost:29092") -> AIOKafkaProducer:
    global _producer
    if _producer is None:
        _producer = AIOKafkaProducer(
            bootstrap_servers=bootstrap_servers,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
        )
        await _producer.start()
    return _producer


async def publish_event(
    service_name: str,
    event_type: str,
    data: dict,
    key: str | None = None,
    bootstrap_servers: str = "localhost:29092",
) -> dict:
    """
    Publie un événement dans le topic Kafka du service.

    Args:
        service_name: "orders", "payments", "stock", "clicks", "notifications"
        event_type:   "ORDER_CREATED", "PAYMENT_SUCCEEDED", etc.
        data:         payload de l'événement
        key:          clé de partitionnement (ex: order_id)
        bootstrap_servers: adresse du broker Kafka
    """
    topic = TOPICS.get(service_name)
    if not topic:
        raise ValueError(f"Service inconnu : {service_name}")

    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": f"{service_name}-service",
        "data": data,
    }

    producer = await get_producer(bootstrap_servers)
    await producer.send_and_wait(topic, value=event, key=key)
    return event


async def close_producer():
    global _producer
    if _producer:
        await _producer.stop()
        _producer = None
