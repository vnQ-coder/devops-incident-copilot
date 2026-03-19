"""Tests for cross-system event correlation."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from detection.correlation import _correlation_score


class FakeEvent:
    """Minimal event for testing correlation scoring."""
    def __init__(self, service, detector_type, metric_name, created_at=None, severity_score=0.5):
        self.id = uuid.uuid4()
        self.service_name = service
        self.detector_type = detector_type
        self.metric_name = metric_name
        self.severity_score = severity_score
        self.created_at = created_at or datetime.now(timezone.utc)


class TestCorrelationScore:
    def test_same_service_same_time(self):
        now = datetime.now(timezone.utc)
        a = FakeEvent("payment", "error_rate_spike", "5xx", now)
        b = FakeEvent("payment", "threshold_breach", "cpu", now + timedelta(seconds=30))
        score = _correlation_score(a, b, {})
        # Same service (0.3) + within 1 min (0.4) = 0.7
        assert score >= 0.7

    def test_dependent_services(self):
        now = datetime.now(timezone.utc)
        a = FakeEvent("payment", "error_rate_spike", "5xx", now)
        b = FakeEvent("redis", "threshold_breach", "connections", now + timedelta(seconds=30))
        deps = {"payment": {"redis", "postgres"}}
        score = _correlation_score(a, b, deps)
        # Time proximity (0.4) + dependency (0.4) = 0.8
        assert score >= 0.7

    def test_unrelated_events(self):
        a = FakeEvent("payment", "error_rate_spike", "5xx",
                      datetime.now(timezone.utc) - timedelta(minutes=10))
        b = FakeEvent("logging", "new_error_pattern", "error_pattern",
                      datetime.now(timezone.utc))
        score = _correlation_score(a, b, {})
        # Different everything, >5 min apart = low score
        assert score < 0.5

    def test_same_metric_different_services(self):
        now = datetime.now(timezone.utc)
        a = FakeEvent("api", "error_rate_spike", "5xx", now)
        b = FakeEvent("web", "error_rate_spike", "5xx", now + timedelta(seconds=60))
        score = _correlation_score(a, b, {})
        # Same detector (0.1) + same metric (0.2) + within 2 min (0.3) = 0.6
        assert score >= 0.5
