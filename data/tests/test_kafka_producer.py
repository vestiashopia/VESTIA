"""Tests pour le producteur Kafka (avec mocks, pas besoin de broker)."""

import sys
import os
import json
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "kafka", "producers"))


@pytest.fixture(autouse=True)
def reset_producer():
    """Reset le producer singleton entre chaque test."""
    import kafka_producer
    kafka_producer._producer = None
    yield
    kafka_producer._producer = None


@pytest.mark.asyncio
async def test_publish_event_sends_to_correct_topic():
    import kafka_producer

    mock_producer = AsyncMock()
    mock_producer.start = AsyncMock()
    mock_producer.send_and_wait = AsyncMock()

    with patch("kafka_producer.AIOKafkaProducer", return_value=mock_producer):
        event = await kafka_producer.publish_event(
            service_name="orders",
            event_type="ORDER_CREATED",
            data={"order_id": 1, "total_cents": 25900},
            key="order-1",
        )

    mock_producer.send_and_wait.assert_called_once()
    call_args = mock_producer.send_and_wait.call_args
    assert call_args[0][0] == "vestia.orders.events" or call_args.kwargs.get("topic") == "vestia.orders.events"


@pytest.mark.asyncio
async def test_publish_event_structure():
    import kafka_producer

    mock_producer = AsyncMock()
    mock_producer.start = AsyncMock()
    mock_producer.send_and_wait = AsyncMock()

    with patch("kafka_producer.AIOKafkaProducer", return_value=mock_producer):
        event = await kafka_producer.publish_event(
            service_name="payments",
            event_type="PAYMENT_SUCCEEDED",
            data={"payment_id": 42, "amount_cents": 5000},
        )

    assert event["event_type"] == "PAYMENT_SUCCEEDED"
    assert event["service"] == "payments-service"
    assert "event_id" in event
    assert "timestamp" in event
    assert event["data"]["payment_id"] == 42


@pytest.mark.asyncio
async def test_publish_event_invalid_service():
    import kafka_producer

    with pytest.raises(ValueError, match="Service inconnu"):
        await kafka_producer.publish_event(
            service_name="unknown",
            event_type="TEST",
            data={},
        )


@pytest.mark.asyncio
async def test_close_producer():
    import kafka_producer

    mock_producer = AsyncMock()
    mock_producer.start = AsyncMock()
    mock_producer.stop = AsyncMock()

    with patch("kafka_producer.AIOKafkaProducer", return_value=mock_producer):
        await kafka_producer.get_producer()
        assert kafka_producer._producer is not None

        await kafka_producer.close_producer()
        assert kafka_producer._producer is None
        mock_producer.stop.assert_called_once()


@pytest.mark.asyncio
async def test_close_producer_when_none():
    import kafka_producer
    await kafka_producer.close_producer()
