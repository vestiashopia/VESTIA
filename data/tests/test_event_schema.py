"""Tests pour le schéma des événements Kafka."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "kafka", "producers"))

from event_schema import TOPICS, ORDER_EVENTS, PAYMENT_EVENTS, STOCK_EVENTS, CLICK_EVENTS, EVENT_TEMPLATE


def test_topics_exist():
    assert len(TOPICS) == 5
    assert "orders" in TOPICS
    assert "payments" in TOPICS
    assert "stock" in TOPICS
    assert "clicks" in TOPICS
    assert "notifications" in TOPICS


def test_topic_naming_convention():
    for key, topic in TOPICS.items():
        assert topic.startswith("vestia."), f"Topic {topic} doit commencer par 'vestia.'"
        assert topic.endswith(".events"), f"Topic {topic} doit finir par '.events'"


def test_order_events_defined():
    assert "ORDER_CREATED" in ORDER_EVENTS
    assert "ORDER_CONFIRMED" in ORDER_EVENTS
    assert "ORDER_CANCELLED" in ORDER_EVENTS


def test_payment_events_defined():
    assert "PAYMENT_SUCCEEDED" in PAYMENT_EVENTS
    assert "PAYMENT_FAILED" in PAYMENT_EVENTS
    assert "REFUND_ISSUED" in PAYMENT_EVENTS


def test_stock_events_defined():
    assert "STOCK_RESERVED" in STOCK_EVENTS
    assert "STOCK_RELEASED" in STOCK_EVENTS
    assert "STOCK_LOW" in STOCK_EVENTS


def test_click_events_defined():
    assert "PAGE_VIEW" in CLICK_EVENTS
    assert "ADD_TO_CART" in CLICK_EVENTS
    assert "SEARCH_QUERY" in CLICK_EVENTS


def test_event_template_structure():
    required_keys = {"event_id", "event_type", "timestamp", "service", "data"}
    assert required_keys == set(EVENT_TEMPLATE.keys())
