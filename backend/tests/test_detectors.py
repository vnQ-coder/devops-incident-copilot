"""Tests for anomaly detection — statistical detectors."""
from __future__ import annotations

import pytest
from datetime import datetime, timezone

from detection.detectors import (
    AnomalyResult,
    ErrorRateSpikeDetector,
    ThresholdBreachDetector,
    RateOfChangeDetector,
    NewErrorPatternDetector,
    update_baseline,
)
from connectors.base import LogEntry


class TestErrorRateSpikeDetector:
    def setup_method(self):
        self.detector = ErrorRateSpikeDetector(z_threshold=3.0)

    def test_no_spike_normal_value(self):
        result = self.detector.check("error_rate", 10.0, 10.0, 2.0, "web")
        assert not result.detected
        assert result.severity_score == 0.0

    def test_spike_detected(self):
        # z-score = (30 - 10) / 2 = 10 > 3
        result = self.detector.check("error_rate", 30.0, 10.0, 2.0, "web")
        assert result.detected
        assert result.severity_score > 0
        assert "spike" in result.description.lower()

    def test_zero_stddev_high_value(self):
        # Zero stddev, value > 2x baseline
        result = self.detector.check("error_rate", 25.0, 10.0, 0.0, "web")
        assert result.detected

    def test_zero_stddev_low_value(self):
        # Zero stddev, value below 2x baseline
        result = self.detector.check("error_rate", 0.5, 10.0, 0.0, "web")
        assert not result.detected

    def test_barely_below_threshold(self):
        # z-score = (15.9 - 10) / 2 = 2.95 < 3
        result = self.detector.check("error_rate", 15.9, 10.0, 2.0, "web")
        assert not result.detected


class TestThresholdBreachDetector:
    def setup_method(self):
        self.detector = ThresholdBreachDetector()

    def test_above_threshold_breach(self):
        result = self.detector.check("cpu", 95.0, 90.0, "above", "api-server")
        assert result.detected
        assert result.severity_score > 0

    def test_above_threshold_no_breach(self):
        result = self.detector.check("cpu", 85.0, 90.0, "above", "api-server")
        assert not result.detected

    def test_below_threshold_breach(self):
        result = self.detector.check("disk_free", 5.0, 10.0, "below", "db")
        assert result.detected

    def test_below_threshold_no_breach(self):
        result = self.detector.check("disk_free", 50.0, 10.0, "below", "db")
        assert not result.detected


class TestRateOfChangeDetector:
    def setup_method(self):
        self.detector = RateOfChangeDetector(change_pct_threshold=50.0)

    def test_large_increase_detected(self):
        result = self.detector.check("latency", 100.0, 200.0, "api")
        assert result.detected
        assert "100%" in result.description

    def test_small_change_not_detected(self):
        result = self.detector.check("latency", 100.0, 110.0, "api")
        assert not result.detected

    def test_zero_previous_value(self):
        result = self.detector.check("errors", 0.0, 10.0, "api")
        assert result.detected

    def test_zero_to_zero(self):
        result = self.detector.check("errors", 0.0, 0.0, "api")
        assert not result.detected


class TestNewErrorPatternDetector:
    def setup_method(self):
        self.detector = NewErrorPatternDetector()

    def test_new_pattern_detected(self):
        log = LogEntry(
            message="NullPointerException at com.app.PaymentService.process",
            timestamp=datetime.now(timezone.utc),
            level="error",
            service="payment",
        )
        result = self.detector.check(log, set())
        assert result.detected

    def test_known_pattern_not_detected(self):
        log = LogEntry(
            message="NullPointerException at com.app.PaymentService.process",
            timestamp=datetime.now(timezone.utc),
            level="error",
            service="payment",
        )
        # First call to get the hash
        first = self.detector.check(log, set())
        known = {first.raw_data["hash"]}

        # Same message should not be detected
        result = self.detector.check(log, known)
        assert not result.detected

    def test_number_normalization(self):
        """Numbers are normalized, so 'error at line 42' and 'error at line 99' are the same pattern."""
        log1 = LogEntry(message="error at line 42", timestamp=datetime.now(timezone.utc), level="error", service="app")
        log2 = LogEntry(message="error at line 99", timestamp=datetime.now(timezone.utc), level="error", service="app")

        r1 = self.detector.check(log1, set())
        r2 = self.detector.check(log2, set())
        assert r1.raw_data["hash"] == r2.raw_data["hash"]


class TestUpdateBaseline:
    def test_first_sample(self):
        mean, std, count = update_baseline(0.0, 0.0, 0, 10.0)
        assert mean == 10.0
        assert std == 0.0
        assert count == 1

    def test_ema_update(self):
        mean, std, count = update_baseline(10.0, 2.0, 10, 15.0, alpha=0.1)
        assert count == 11
        # New mean should be between 10 and 15, closer to 10
        assert 10.0 < mean < 15.0
        assert mean == pytest.approx(10.5, abs=0.1)

    def test_stddev_increases_with_outlier(self):
        _, std_before, _ = update_baseline(10.0, 1.0, 100, 10.0, alpha=0.1)
        _, std_after, _ = update_baseline(10.0, 1.0, 100, 50.0, alpha=0.1)
        assert std_after > std_before
