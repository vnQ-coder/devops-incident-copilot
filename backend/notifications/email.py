"""Email notification channel — sends alerts via SMTP."""
from __future__ import annotations

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

from notifications.base import BaseNotifier, IncidentAlert
from utils.logging import get_logger

logger = get_logger(__name__)

SEVERITY_COLOR = {"critical": "#dc2626", "high": "#ea580c", "medium": "#ca8a04", "low": "#16a34a"}


class EmailNotifier(BaseNotifier):
    channel_type = "email"

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self._smtp_host = config.get("smtp_host", "smtp.gmail.com")
        self._smtp_port = int(config.get("smtp_port", 587))
        self._smtp_user = config.get("smtp_user", "")
        self._smtp_password = config.get("smtp_password", "")
        self._from_email = config.get("from_email", self._smtp_user)
        self._to_emails = config.get("to_emails", [])
        self._use_tls = config.get("use_tls", True)

    async def send(self, alert: IncidentAlert) -> bool:
        if not self._to_emails or not self._smtp_user:
            logger.warning("email_not_configured")
            return False

        subject = f"[{alert.severity.upper()}] {alert.title}"
        html = self._build_html(alert)

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self._from_email
        msg["To"] = ", ".join(self._to_emails)
        msg.attach(MIMEText(html, "html"))

        try:
            with smtplib.SMTP(self._smtp_host, self._smtp_port) as server:
                if self._use_tls:
                    server.starttls()
                server.login(self._smtp_user, self._smtp_password)
                server.sendmail(self._from_email, self._to_emails, msg.as_string())
            logger.info("email_alert_sent", incident_id=alert.incident_id, recipients=len(self._to_emails))
            return True
        except Exception as e:
            logger.error("email_send_error", error=str(e))
            return False

    async def test(self) -> bool:
        try:
            with smtplib.SMTP(self._smtp_host, self._smtp_port, timeout=10) as server:
                if self._use_tls:
                    server.starttls()
                server.login(self._smtp_user, self._smtp_password)
            return True
        except Exception:
            return False

    def _build_html(self, alert: IncidentAlert) -> str:
        color = SEVERITY_COLOR.get(alert.severity, "#6b7280")

        similar_html = ""
        if alert.similar_incidents:
            rows = ""
            for inc in alert.similar_incidents[:3]:
                sim_pct = int(inc.get("similarity", 0) * 100)
                rows += f"<tr><td>{sim_pct}%</td><td>{inc.get('summary', '')[:100]}</td><td>{inc.get('resolution', '')[:80]}</td></tr>"
            similar_html = f"""
            <h3>Similar Past Incidents</h3>
            <table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;width:100%">
                <tr><th>Match</th><th>Summary</th><th>Resolution</th></tr>
                {rows}
            </table>"""

        fixes_html = ""
        if alert.fixes:
            items = ""
            for fix in alert.fixes[:5]:
                cmd = f"<br><code>{fix['command']}</code>" if fix.get('command') else ""
                items += f"<li><strong>{fix.get('title', '')}</strong>: {fix.get('description', '')}{cmd}</li>"
            fixes_html = f"<h3>Suggested Fixes</h3><ol>{items}</ol>"

        return f"""
        <div style="font-family:sans-serif;max-width:600px;margin:0 auto">
            <div style="background:{color};color:white;padding:16px;border-radius:8px 8px 0 0">
                <h2 style="margin:0">{alert.severity.upper()}: {alert.title}</h2>
            </div>
            <div style="padding:16px;border:1px solid #e5e7eb;border-top:none;border-radius:0 0 8px 8px">
                <p><strong>Root cause:</strong> {alert.root_cause}</p>
                <p><strong>Confidence:</strong> {int(alert.confidence * 100)}%</p>
                <p><strong>Service:</strong> {alert.service} | <strong>Source:</strong> {alert.source}</p>
                <p><strong>Detected:</strong> {alert.detected_at}</p>
                {similar_html}
                {fixes_html}
            </div>
        </div>"""
