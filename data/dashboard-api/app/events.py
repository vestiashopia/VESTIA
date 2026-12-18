"""Ingestion des clics du front vers Kafka (topic vestia.clicks.events).

Le front ne parle pas directement à Kafka : il appelle POST /api/v1/events/clicks.
Ce module écrit uniquement dans Kafka, jamais dans le lakehouse (qui reste en lecture seule ici).
"""
import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone

from aiokafka import AIOKafkaProducer

from app.config import settings

logger = logging.getLogger(__name__)

CLICKS_TOPIC = "vestia.clicks.events"
_producer: AIOKafkaProducer | None = None


async def _get_producer() -> AIOKafkaProducer:
    global _producer
    if _producer is None:
        producer = AIOKafkaProducer(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
            request_timeout_ms=3000,
        )
        await asyncio.wait_for(producer.start(), timeout=3)
        _producer = producer
    return _producer


async def publish_click(event_type: str, data: dict) -> bool:
    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": "frontend",
        "data": data,
    }
    try:
        producer = await _get_producer()
        await asyncio.wait_for(
            producer.send_and_wait(CLICKS_TOPIC, value=event, key=data.get("product_id")), timeout=3
        )
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Click event dropped (%s): %s", event_type, exc)
        return False


async def close_producer() -> None:
    global _producer
    if _producer is not None:
        await _producer.stop()
        _producer = None
