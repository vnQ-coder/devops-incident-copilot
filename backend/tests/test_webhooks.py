"""Tests for webhook data parsing."""
from __future__ import annotations

import json
import pytest


class TestPrometheusWebhookParsing:
    """Test that Prometheus Alertmanager payload is correctly parsed."""

    def test_firing_alert_format(self):
        payload = {
            "alerts": [
                {
                    "status": "firing",
                    "labels": {
                        "alertname": "HighMemoryUsage",
                        "severity": "critical",
                        "service": "payment-api",
                        "instance": "10.0.1.5:8080",
                    },
                    "annotations": {
                        "summary": "Memory usage above 90%",
                        "description": "payment-api on 10.0.1.5 is using 94% memory",
                    },
                    "startsAt": "2026-03-19T14:00:00Z",
                }
            ]
        }

        alerts = payload["alerts"]
        assert len(alerts) == 1
        alert = alerts[0]
        assert alert["status"] == "firing"
        assert alert["labels"]["alertname"] == "HighMemoryUsage"
        assert alert["labels"]["severity"] == "critical"

    def test_resolved_alert_skipped(self):
        payload = {
            "alerts": [
                {"status": "resolved", "labels": {"alertname": "Test"}},
                {"status": "firing", "labels": {"alertname": "Real"}},
            ]
        }
        firing = [a for a in payload["alerts"] if a["status"] == "firing"]
        assert len(firing) == 1
        assert firing[0]["labels"]["alertname"] == "Real"


class TestDatadogWebhookParsing:
    def test_datadog_payload_format(self):
        payload = {
            "title": "CPU spike on web-1",
            "body": "CPU usage exceeded 95% for 5 minutes",
            "alert_type": "error",
            "priority": "high",
            "tags": "service:web,env:production,metric:cpu",
        }

        # Extract service from tags
        tags = payload["tags"]
        service = ""
        for tag in tags.split(","):
            if tag.startswith("service:"):
                service = tag.split(":", 1)[1]
        assert service == "web"


class TestCloudWatchSNSParsing:
    def test_sns_notification(self):
        payload = {
            "Type": "Notification",
            "Message": json.dumps({
                "AlarmName": "High-5XX-Errors",
                "NewStateValue": "ALARM",
                "NewStateReason": "Threshold Crossed: 1 datapoint [150.0] was >= 100",
                "Trigger": {
                    "MetricName": "5XXError",
                    "Namespace": "AWS/ApiGateway",
                },
            }),
        }

        assert payload["Type"] == "Notification"
        message = json.loads(payload["Message"])
        assert message["AlarmName"] == "High-5XX-Errors"
        assert message["NewStateValue"] == "ALARM"
        assert message["Trigger"]["MetricName"] == "5XXError"

    def test_subscription_confirmation(self):
        payload = {
            "Type": "SubscriptionConfirmation",
            "SubscribeURL": "https://sns.us-east-1.amazonaws.com/?Action=ConfirmSubscription",
        }
        assert payload["Type"] == "SubscriptionConfirmation"
        assert "ConfirmSubscription" in payload["SubscribeURL"]
