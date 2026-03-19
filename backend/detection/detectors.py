"""Statistical anomaly detectors — no ML, just math."""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from connectors.base import LogEntry, MetricPoint


@dataclass
class AnomalyResult:
    """Result from an anomaly detector."""
    detected: bool
    detector_type: str
    metric_name: str
    service: str
    current_value: float
    baseline_value: float
    severity_score: float  # 0.0 - 1.0
    description: str
    raw_data: dict[str, Any]


class ErrorRateSpikeDetector:
    """Detect when error rate exceeds N standard deviations from baseline."""

    detector_type = "error_rate_spike"

    def __init__(self, z_threshold: float = 3.0):
        self.z_threshold = z_threshold

    def check(
        self,
        metric_name: str,
        current_value: float,
        baseline_mean: float,
        baseline_stddev: float,
        service: str = "",
    ) -> AnomalyResult:
        if baseline_stddev == 0:
            # No variance in baseline — any significant value is anomalous
            detected = current_value > baseline_mean * 2 and current_value > 1
            z_score = float("inf") if detected else 0
        else:
            z_score = (current_value - baseline_mean) / baseline_stddev
            detected = z_score > self.z_threshold

        severity = min(1.0, max(0.0, (z_score - self.z_threshold) / 5)) if detected else 0.0

        return AnomalyResult(
            detected=detected,
            detector_type=self.detector_type,
            metric_name=metric_name,
            service=service,
            current_value=current_value,
            baseline_value=baseline_mean,
            severity_score=severity,
            description=f"Error rate spike: {current_value:.1f} (baseline: {baseline_mean:.1f} ± {baseline_stddev:.1f}, z={z_score:.1f})",
            raw_data={"z_score": z_score, "threshold": self.z_threshold},
        )


class ThresholdBreachDetector:
    """Detect when a metric crosses a user-defined threshold."""

    detector_type = "threshold_breach"

    def check(
        self,
        metric_name: str,
        current_value: float,
        threshold: float,
        direction: str = "above",  # "above" or "below"
        service: str = "",
    ) -> AnomalyResult:
        if direction == "above":
            detected = current_value > threshold
        else:
            detected = current_value < threshold

        overshoot = abs(current_value - threshold) / max(threshold, 1)
        severity = min(1.0, overshoot)

        return AnomalyResult(
            detected=detected,
            detector_type=self.detector_type,
            metric_name=metric_name,
            service=service,
            current_value=current_value,
            baseline_value=threshold,
            severity_score=severity if detected else 0.0,
            description=f"Threshold breach: {metric_name} = {current_value:.1f} ({direction} {threshold})",
            raw_data={"threshold": threshold, "direction": direction},
        )


class RateOfChangeDetector:
    """Detect when a metric changes by more than X% within a time window."""

    detector_type = "rate_of_change"

    def __init__(self, change_pct_threshold: float = 50.0):
        self.threshold = change_pct_threshold

    def check(
        self,
        metric_name: str,
        previous_value: float,
        current_value: float,
        service: str = "",
    ) -> AnomalyResult:
        if previous_value == 0:
            pct_change = 100.0 if current_value > 0 else 0.0
        else:
            pct_change = abs((current_value - previous_value) / previous_value) * 100

        detected = pct_change > self.threshold

        severity = min(1.0, (pct_change - self.threshold) / 100) if detected else 0.0

        return AnomalyResult(
            detected=detected,
            detector_type=self.detector_type,
            metric_name=metric_name,
            service=service,
            current_value=current_value,
            baseline_value=previous_value,
            severity_score=severity,
            description=f"Rapid change: {metric_name} changed {pct_change:.0f}% ({previous_value:.1f} → {current_value:.1f})",
            raw_data={"pct_change": pct_change, "threshold": self.threshold},
        )


class NewErrorPatternDetector:
    """Detect previously unseen error patterns in logs."""

    detector_type = "new_error_pattern"

    def check(
        self,
        log_entry: LogEntry,
        known_hashes: set[str],
    ) -> AnomalyResult:
        # Hash the error message (normalize whitespace and numbers)
        import re
        normalized = re.sub(r'\d+', 'N', log_entry.message.strip())
        normalized = re.sub(r'\s+', ' ', normalized)
        msg_hash = hashlib.md5(normalized.encode()).hexdigest()[:16]

        detected = msg_hash not in known_hashes

        return AnomalyResult(
            detected=detected,
            detector_type=self.detector_type,
            metric_name="error_pattern",
            service=log_entry.service,
            current_value=1,
            baseline_value=0,
            severity_score=0.7 if detected else 0.0,
            description=f"New error pattern in {log_entry.service}: {log_entry.message[:200]}",
            raw_data={"hash": msg_hash, "message": log_entry.message[:500]},
        )


def update_baseline(
    current_mean: float,
    current_stddev: float,
    sample_count: int,
    new_value: float,
    alpha: float = 0.1,
) -> tuple[float, float, int]:
    """Update baseline using exponential moving average.

    Returns: (new_mean, new_stddev, new_sample_count)
    """
    if sample_count == 0:
        return new_value, 0.0, 1

    new_mean = current_mean * (1 - alpha) + new_value * alpha
    variance = current_stddev ** 2
    new_variance = variance * (1 - alpha) + alpha * (new_value - new_mean) ** 2
    new_stddev = math.sqrt(max(0, new_variance))

    return new_mean, new_stddev, sample_count + 1
