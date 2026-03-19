"""Tests for credential encryption utility."""
from __future__ import annotations

import pytest
from utils.crypto import (
    encrypt_value,
    decrypt_value,
    encrypt_config,
    decrypt_config,
    mask_config,
    _ENCRYPTED_PREFIX,
)


class TestEncryptDecrypt:
    def test_encrypt_decrypt_roundtrip(self):
        original = "sk-or-v1-abc123secret"
        encrypted = encrypt_value(original)
        assert encrypted.startswith(_ENCRYPTED_PREFIX)
        assert encrypted != original
        decrypted = decrypt_value(encrypted)
        assert decrypted == original

    def test_empty_string_passthrough(self):
        assert encrypt_value("") == ""
        assert decrypt_value("") == ""

    def test_already_encrypted_passthrough(self):
        encrypted = encrypt_value("my-secret")
        double_encrypted = encrypt_value(encrypted)
        assert double_encrypted == encrypted  # Should not double-encrypt

    def test_non_encrypted_passthrough(self):
        plain = "not-encrypted-value"
        assert decrypt_value(plain) == plain  # No prefix, returns as-is


class TestConfigEncryption:
    def test_sensitive_keys_encrypted(self):
        config = {
            "api_key": "sk-123",
            "region": "us-east-1",
            "endpoint": "https://api.example.com",
            "secret_key": "supersecret",
        }
        encrypted = encrypt_config(config)

        # Sensitive keys should be encrypted
        assert encrypted["api_key"].startswith(_ENCRYPTED_PREFIX)
        assert encrypted["secret_key"].startswith(_ENCRYPTED_PREFIX)

        # Non-sensitive keys should be unchanged
        assert encrypted["region"] == "us-east-1"
        assert encrypted["endpoint"] == "https://api.example.com"

    def test_config_roundtrip(self):
        config = {
            "api_key": "sk-123",
            "region": "us-east-1",
            "password": "mypass",
        }
        encrypted = encrypt_config(config)
        decrypted = decrypt_config(encrypted)
        assert decrypted == config

    def test_nested_config_encryption(self):
        config = {
            "credentials": {
                "api_key": "nested-secret",
                "region": "us-west-2",
            },
            "name": "my-connector",
        }
        encrypted = encrypt_config(config)
        assert encrypted["credentials"]["api_key"].startswith(_ENCRYPTED_PREFIX)
        assert encrypted["credentials"]["region"] == "us-west-2"
        assert encrypted["name"] == "my-connector"


class TestMaskConfig:
    def test_mask_sensitive_values(self):
        config = {
            "api_key": "sk-1234567890abcdef",
            "region": "us-east-1",
            "password": "short",
        }
        masked = mask_config(config)
        assert "***" in masked["api_key"]
        assert masked["api_key"] != config["api_key"]
        assert masked["region"] == "us-east-1"  # Not sensitive
        assert masked["password"] == "***"  # Too short to show prefix

    def test_mask_encrypted_values(self):
        config = {"api_key": f"{_ENCRYPTED_PREFIX}someciphertext"}
        masked = mask_config(config)
        assert masked["api_key"] == "***encrypted***"
