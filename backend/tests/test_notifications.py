"""Tests for notification system."""
from __future__ import annotations

import pytest
from notifications.base import IncidentAlert, BaseNotifier
from notifications.slack import SlackNotifier, SEVERITY_EMOJI
from notifications.email import EmailNotifier, SEVERITY_COLOR


class TestIncidentAlert:
    def test_alert_construction(self):
        alert = IncidentAlert(
            incident_id="test-123",
            severity="critical",
            title="Redis connection pool exhausted",
            root_cause="maxclients limit reached",
            confidence=0.92,
            service="payment-service",
            source="CloudWatch",
            fixes=[{"title": "Increase maxclients", "command": "redis-cli CONFIG SET maxclients 512"}],
            similar_incidents=[],
            detected_at="2026-03-19T14:00:00Z",
            detector_type="error_rate_spike",
        )
        assert alert.severity == "critical"
        assert alert.confidence == 0.92
        assert len(alert.fixes) == 1


class TestSlackNotifier:
    def test_severity_emojis(self):
        assert SEVERITY_EMOJI["critical"] == "🔴"
        assert SEVERITY_EMOJI["high"] == "🟠"
        assert SEVERITY_EMOJI["medium"] == "🟡"
        assert SEVERITY_EMOJI["low"] == "🟢"

    def test_no_webhook_returns_false(self):
        notifier = SlackNotifier({"webhook_url": ""})
        import asyncio
        alert = _make_test_alert()
        result = asyncio.get_event_loop().run_until_complete(notifier.send(alert))
        assert result is False

    def test_block_building(self):
        notifier = SlackNotifier({"webhook_url": "https://hooks.slack.com/test"})
        alert = _make_test_alert()
        blocks = notifier._build_blocks(alert, "🔴")
        assert len(blocks) >= 2
        assert blocks[0]["type"] == "header"
        assert "CRITICAL" in blocks[0]["text"]["text"]

    def test_blocks_with_similar_incidents(self):
        notifier = SlackNotifier({"webhook_url": "https://hooks.slack.com/test"})
        alert = _make_test_alert()
        alert.similar_incidents = [
            {"similarity": 0.87, "summary": "Same issue last week", "resolution": "Increased maxclients"}
        ]
        blocks = notifier._build_blocks(alert, "🔴")
        texts = [b.get("text", {}).get("text", "") for b in blocks if "text" in b]
        assert any("Similar" in t or "similar" in t for t in texts)


class TestEmailNotifier:
    def test_severity_colors(self):
        assert SEVERITY_COLOR["critical"] == "#dc2626"
        assert SEVERITY_COLOR["low"] == "#16a34a"

    def test_no_config_returns_false(self):
        notifier = EmailNotifier({})
        import asyncio
        alert = _make_test_alert()
        result = asyncio.get_event_loop().run_until_complete(notifier.send(alert))
        assert result is False

    def test_html_building(self):
        notifier = EmailNotifier({
            "smtp_host": "smtp.test.com",
            "smtp_user": "test@test.com",
            "smtp_password": "pass",
            "to_emails": ["ops@test.com"],
        })
        alert = _make_test_alert()
        html = notifier._build_html(alert)
        assert "CRITICAL" in html
        assert "Redis connection pool" in html
        assert "#dc2626" in html  # Critical color


def _make_test_alert() -> IncidentAlert:
    return IncidentAlert(
        incident_id="test-123",
        severity="critical",
        title="Redis connection pool exhausted",
        root_cause="maxclients limit reached",
        confidence=0.92,
        service="payment-service",
        source="CloudWatch",
        fixes=[{"title": "Increase maxclients", "description": "Run redis-cli", "command": "redis-cli CONFIG SET maxclients 512"}],
        similar_incidents=[],
        detected_at="2026-03-19T14:00:00Z",
        detector_type="error_rate_spike",
    )
