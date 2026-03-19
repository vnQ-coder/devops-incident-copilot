"""Tests for POST /api/analyze (validation and stub response)."""
from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient


def test_analyze_missing_file_returns_422(client: TestClient) -> None:
    """POST /api/analyze without file returns 422."""
    response = client.post("/api/analyze")
    assert response.status_code == 422


def test_analyze_with_valid_log_returns_201_and_mock(client: TestClient) -> None:
    """POST /api/analyze with .log file returns mock analysis."""
    content = b"2024-01-15 10:00:00 ERROR Something went wrong\n"
    response = client.post(
        "/api/analyze",
        files={"file": ("test.log", io.BytesIO(content), "text/plain")},
    )
    assert response.status_code == 200
    data = response.json()
    assert "id" in data
    assert data["severity"] in ("critical", "high", "medium", "low")
    assert 0 <= data["confidence"] <= 1
    assert "summary" in data
    assert "fixes" in data
    assert data["metadata"]["filename"] == "test.log"
    assert data["metadata"]["size"] == len(content)


def test_analyze_disallowed_extension_returns_400(client: TestClient) -> None:
    """POST /api/analyze with .exe or other disallowed type returns 400."""
    response = client.post(
        "/api/analyze",
        files={"file": ("script.exe", io.BytesIO(b"binary"), "application/octet-stream")},
    )
    assert response.status_code == 400
    data = response.json()
    assert data.get("error") is True
    assert data.get("code") == "VALIDATION_ERROR"
