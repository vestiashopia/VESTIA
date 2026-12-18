"""Publication d'événements Kafka (format défini dans data/kafka/producers/event_schema.py).

Best effort : une panne Kafka ne doit jamais faire échouer une requête métier.
Si le broker est injoignable, l'événement est journalisé puis abandonné, et une
nouvelle connexion est tentée au plus tôt RETRY_AFTER_SECONDS plus tard.
"""
import asyncio
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from aiokafka import AIOKafkaProducer

from app.core.config import settings

logger = logging.getLogger(__name__)

TOPICS = {
    "orders": "vestia.orders.events",
    "payments": "vestia.payments.events",
    "stock": "vestia.stock.events",
    "clicks": "vestia.clicks.events",
    "notifications": "vestia.notifications.events",
}

SERVICE_NAME = "notification-service"
RETRY_AFTER_SECONDS = 30
SEND_TIMEOUT_SECONDS = 3

_producer: AIOKafkaProducer | None = None
_last_failure = 0.0
_lock = asyncio.Lock()


async def _get_producer() -> AIOKafkaProducer | None:
    global _producer, _last_failure
    if _producer is not None:
        return _producer
    if time.monotonic() - _last_failure < RETRY_AFTER_SECONDS:
        return None
    async with _lock:
        if _producer is not None:
            return _producer
        producer = AIOKafkaProducer(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
            request_timeout_ms=SEND_TIMEOUT_SECONDS * 1000,
            # Événement métier : confirmé seulement quand toutes les répliques en ligne l'ont écrit,
            # sans doublon en cas de nouvel envoi (producteur idempotent)
            acks="all",
            enable_idempotence=True,
        )
        try:
            await asyncio.wait_for(producer.start(), timeout=SEND_TIMEOUT_SECONDS)
            _producer = producer
        except Exception as exc:  # noqa: BLE001
            _last_failure = time.monotonic()
            logger.warning("Kafka unavailable (%s): events will be dropped for %ss", exc, RETRY_AFTER_SECONDS)
            try:
                await producer.stop()
            except Exception:  # noqa: BLE001
                pass
            return None
    return _producer


async def publish_event(topic_key: str, event_type: str, data: dict[str, Any], key: str | int | None = None) -> bool:
    """Publie {event_id, event_type, timestamp, service, data} dans le topic. Ne lève jamais."""
    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": SERVICE_NAME,
        "data": data,
    }
    producer = await _get_producer()
    if producer is None:
        logger.info("Kafka event dropped: %s %s", event_type, data)
        return False
    try:
        await asyncio.wait_for(
            producer.send_and_wait(TOPICS[topic_key], value=event, key=None if key is None else str(key)),
            timeout=SEND_TIMEOUT_SECONDS,
        )
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Kafka publish failed for %s: %s", event_type, exc)
        return False


async def close_producer() -> None:
    global _producer
    if _producer is not None:
        await _producer.stop()
        _producer = None
