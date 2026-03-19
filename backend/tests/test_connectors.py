"""Tests for connector implementations."""
from __future__ import annotations

import pytest
from connectors.base import MetricPoint, LogEntry, ConnectorHealth, BaseConnector
from connectors.registry import get_connector, list_connector_types, get_connector_class


class TestConnectorRegistry:
    def test_list_types(self):
        types = list_connector_types()
        assert len(types) >= 3
        type_names = [t["type"] for t in types]
        assert "cloudwatch" in type_names
        assert "datadog" in type_names
        assert "prometheus" in type_names

    def test_get_connector_valid(self):
        connector = get_connector("prometheus", {"prometheus_url": "http://localhost:9090"})
        assert connector is not None
        assert hasattr(connector, "fetch_metrics")

    def test_get_connector_invalid(self):
        with pytest.raises(ValueError, match="Unknown connector type"):
            get_connector("nonexistent", {})

    def test_get_connector_class(self):
        cls = get_connector_class("cloudwatch")
        assert cls is not None
        assert issubclass(cls, BaseConnector)


class TestConnectorValidation:
    def test_cloudwatch_validation(self):
        connector = get_connector("cloudwatch", {})
        errors = connector.validate_config()
        assert len(errors) > 0  # Missing required fields

    def test_cloudwatch_valid_config(self):
        connector = get_connector("cloudwatch", {
            "aws_access_key_id": "AKIA...",
            "aws_secret_access_key": "secret",
            "region": "us-east-1",
        })
        errors = connector.validate_config()
        assert len(errors) == 0

    def test_datadog_validation(self):
        connector = get_connector("datadog", {})
        errors = connector.validate_config()
        assert len(errors) > 0

    def test_prometheus_validation(self):
        connector = get_connector("prometheus", {"prometheus_url": "http://prom:9090"})
        errors = connector.validate_config()
        assert len(errors) == 0


class TestDataTypes:
    def test_metric_point(self):
        from datetime import datetime, timezone
        m = MetricPoint(
            metric_name="cpu", value=75.5,
            timestamp=datetime.now(timezone.utc), service="web",
        )
        assert m.metric_name == "cpu"
        assert m.value == 75.5

    def test_log_entry(self):
        from datetime import datetime, timezone
        l = LogEntry(
            message="NullPointerException",
            timestamp=datetime.now(timezone.utc),
            level="error", service="api",
        )
        assert l.level == "error"

    def test_connector_health(self):
        h = ConnectorHealth(is_healthy=True, message="OK")
        assert h.is_healthy
