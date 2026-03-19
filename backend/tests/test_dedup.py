"""Tests for alert deduplication logic."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from detection.dedup import build_dedup_key, DEFAULT_COOLDOWN_MINUTES, ESCALATION_THRESHOLD


class TestBuildDedupKey:
    def test_key_format(self):
        class FakeEvent:
            connector_id = uuid.uuid4()
            detector_type = "error_rate_spike"
            metric_name = "5XXError"
            service_name = "payment-service"

        event = FakeEvent()
        key = build_dedup_key(event)
        assert str(event.connector_id) in key
        assert "error_rate_spike" in key
        assert "5XXError" in key
        assert "payment-service" in key

    def test_different_events_different_keys(self):
        class Event1:
            connector_id = uuid.uuid4()
            detector_type = "error_rate_spike"
            metric_name = "5XXError"
            service_name = "api"

        class Event2:
            connector_id = Event1.connector_id
            detector_type = "threshold_breach"
            metric_name = "cpu"
            service_name = "api"

        assert build_dedup_key(Event1()) != build_dedup_key(Event2())


class TestDedupConstants:
    def test_cooldown_is_reasonable(self):
        assert 5 <= DEFAULT_COOLDOWN_MINUTES <= 60

    def test_escalation_threshold_is_reasonable(self):
        assert 3 <= ESCALATION_THRESHOLD <= 20
