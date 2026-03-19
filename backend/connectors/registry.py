"""Connector type registry — maps connector_type strings to connector classes."""
from __future__ import annotations

from typing import Any, Type

from connectors.base import BaseConnector

_REGISTRY: dict[str, Type[BaseConnector]] = {}


def register_connector(connector_type: str, cls: Type[BaseConnector]):
    """Register a connector class."""
    _REGISTRY[connector_type] = cls


def get_connector_class(connector_type: str) -> Type[BaseConnector] | None:
    """Get a connector class by type name."""
    return _REGISTRY.get(connector_type)


def get_connector(connector_type: str, config: dict[str, Any]) -> BaseConnector:
    """Instantiate a connector by type name and config."""
    cls = _REGISTRY.get(connector_type)
    if cls is None:
        raise ValueError(f"Unknown connector type: {connector_type}. Available: {list(_REGISTRY.keys())}")
    return cls(config)


def list_connector_types() -> list[dict[str, str]]:
    """List all registered connector types."""
    return [
        {"type": k, "name": k.replace("_", " ").title()}
        for k in _REGISTRY
    ]


# Auto-register connectors on import
def _auto_register():
    from connectors.cloudwatch import CloudWatchConnector
    from connectors.datadog import DatadogConnector
    from connectors.prometheus import PrometheusConnector

    register_connector("cloudwatch", CloudWatchConnector)
    register_connector("datadog", DatadogConnector)
    register_connector("prometheus", PrometheusConnector)


_auto_register()
