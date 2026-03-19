"""Slack notification channel — sends alerts via webhook or Bot API."""
from __future__ import annotations

from typing import Any

import httpx

from notifications.base import BaseNotifier, IncidentAlert
from utils.logging import get_logger

logger = get_logger(__name__)

SEVERITY_EMOJI = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}


class SlackNotifier(BaseNotifier):
    channel_type = "slack"

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self._webhook_url = config.get("webhook_url", "")

    async def send(self, alert: IncidentAlert) -> bool:
        if not self._webhook_url:
            logger.warning("slack_no_webhook")
            return False

        emoji = SEVERITY_EMOJI.get(alert.severity, "⚪")
        blocks = self._build_blocks(alert, emoji)

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(self._webhook_url, json={"blocks": blocks})
                success = resp.status_code == 200
                if not success:
                    logger.warning("slack_send_failed", status=resp.status_code, body=resp.text[:200])
                else:
                    logger.info("slack_alert_sent", incident_id=alert.incident_id)
                return success
        except Exception as e:
            logger.error("slack_send_error", error=str(e))
            return False

    async def test(self) -> bool:
        if not self._webhook_url:
            return False
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(self._webhook_url, json={
                    "text": "DevOps Copilot: Test notification - connection successful!"
                })
                return resp.status_code == 200
        except Exception:
            return False

    def _build_blocks(self, alert: IncidentAlert, emoji: str) -> list[dict]:
        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": f"{emoji} {alert.severity.upper()}: {alert.title}"}
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*Root cause:* {alert.root_cause}\n*Confidence:* {int(alert.confidence * 100)}%\n*Service:* {alert.service}\n*Source:* {alert.source}"}
            },
        ]

        # Similar past incidents
        if alert.similar_incidents:
            similar_text = ""
            for inc in alert.similar_incidents[:2]:
                sim_pct = int(inc.get("similarity", 0) * 100)
                similar_text += f"\n• *{sim_pct}% similar* — {inc.get('summary', 'N/A')[:100]}"
                if inc.get("resolution"):
                    similar_text += f"\n  _Fix: {inc['resolution'][:80]}_"
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*📊 Similar past incidents:*{similar_text}"}
            })

        # Fixes
        if alert.fixes:
            fix_text = ""
            for i, fix in enumerate(alert.fixes[:3], 1):
                fix_text += f"\n{i}. *{fix.get('title', '')}*"
                if fix.get("command"):
                    fix_text += f"\n   `{fix['command']}`"
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*🔧 Suggested fixes:*{fix_text}"}
            })

        # Context
        blocks.append({
            "type": "context",
            "elements": [
                {"type": "mrkdwn", "text": f"Detector: {alert.detector_type} | Detected at {alert.detected_at}"}
            ]
        })

        if alert.dashboard_url:
            blocks.append({
                "type": "actions",
                "elements": [{
                    "type": "button",
                    "text": {"type": "plain_text", "text": "View in Dashboard"},
                    "url": alert.dashboard_url,
                }]
            })

        return blocks
