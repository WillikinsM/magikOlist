"""Unit tests for security vault, AES-256-GCM encryption, and secret masking."""

import pytest
from magikolist.core.security import SecretVault


def test_encryption_and_decryption_roundtrip():
    vault = SecretVault(master_secret="test-master-secret-key-at-least-32-characters!")
    api_key = "AIzaSyD-sample-test-gemini-key-1234567890"

    encrypted = vault.encrypt(api_key, user_salt="user_alice")
    assert encrypted != api_key
    assert len(encrypted) > 20

    decrypted = vault.decrypt(encrypted, user_salt="user_alice")
    assert decrypted == api_key


def test_different_salts_fail_decryption():
    vault = SecretVault(master_secret="test-master-secret-key-at-least-32-characters!")
    api_key = "AIzaSyD-sample-test-gemini-key-1234567890"

    encrypted = vault.encrypt(api_key, user_salt="user_alice")

    with pytest.raises(ValueError, match="Decryption failed"):
        vault.decrypt(encrypted, user_salt="user_bob")


def test_secret_masking():
    vault = SecretVault()
    assert vault.mask("AIzaSyD1234567890abcdef") == "AIzaSy...cdef"
    assert vault.mask("short") == "****"
    assert vault.mask(None) == ""


def test_spa_static_path_traversal_blocked():
    from fastapi.testclient import TestClient
    from magikolist.api.main import app

    client = TestClient(app)
    for malicious_path in ("/../../etc/passwd", "/%2e%2e/%2e%2e/etc/passwd", "//etc/passwd", "/../.env"):
        resp = client.get(malicious_path)
        assert "root:x:0:0" not in resp.text
        assert "YTMUSIC_CLIENT_SECRET" not in resp.text
