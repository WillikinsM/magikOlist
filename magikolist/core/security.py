"""Security utilities: AES-256-GCM encryption for BYOK keys, security headers & rate limiting."""

import base64
import os
import time
from collections import defaultdict
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes

from magikolist.core.config import settings


class SecretVault:
    """AES-256-GCM authenticated encryption for sensitive credentials at rest."""

    def __init__(self, master_secret: str | None = None):
        self._secret = (master_secret or settings.SECRET_KEY).encode("utf-8")

    def _derive_key(self, salt: bytes) -> bytes:
        """Derives a 256-bit AES key using HKDF-SHA256 with user/session salt."""
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            info=b"magikolist-byok-vault-v1",
        )
        return hkdf.derive(self._secret)

    def encrypt(self, plaintext: str, user_salt: str = "default") -> str:
        """Encrypts plaintext string to Base64-encoded payload (salt + nonce + ciphertext + tag)."""
        if not plaintext:
            return ""
        salt = user_salt.encode("utf-8")
        key = self._derive_key(salt)
        aesgcm = AESGCM(key)
        nonce = os.urandom(12)  # 96-bit recommended standard nonce for GCM
        ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)
        # Store as base64: nonce (12) + ciphertext_with_tag
        payload = nonce + ciphertext
        return base64.b64encode(payload).decode("utf-8")

    def decrypt(self, encrypted_b64: str, user_salt: str = "default") -> str:
        """Decrypts Base64-encoded AES-256-GCM payload back to plaintext."""
        if not encrypted_b64:
            return ""
        try:
            payload = base64.b64decode(encrypted_b64.encode("utf-8"))
            if len(payload) < 28:  # 12-byte nonce + 16-byte tag minimum
                raise ValueError("Invalid ciphertext length")
            nonce = payload[:12]
            ciphertext = payload[12:]
            salt = user_salt.encode("utf-8")
            key = self._derive_key(salt)
            aesgcm = AESGCM(key)
            plaintext = aesgcm.decrypt(nonce, ciphertext, None)
            return plaintext.decode("utf-8")
        except Exception as e:
            raise ValueError(f"Decryption failed: invalid key or corrupted payload: {e}") from e

    @staticmethod
    def mask(secret: str | None) -> str:
        """Safely masks a secret string for UI presentation (e.g., AIzaSy...****)."""
        if not secret:
            return ""
        if len(secret) <= 8:
            return "****"
        return f"{secret[:6]}...{secret[-4:]}"


vault = SecretVault()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Enforces OWASP recommended HTTP security headers."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        headers = response.headers

        # Prevent MIME type sniffing
        headers["X-Content-Type-Options"] = "nosniff"
        # Prevent clickjacking in frames
        headers["X-Frame-Options"] = "DENY"
        # XSS protection legacy header
        headers["X-XSS-Protection"] = "1; mode=block"
        # Strict referrer policy
        headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        # Permissions policy to disable unnecessary browser features
        headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"

        # Content Security Policy (allows inline scripts/styles for Preact bundle, blocks unauthorized origins)
        csp = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "img-src 'self' data: https: blob:; "
            "connect-src 'self' https://music.youtube.com https://generativelanguage.googleapis.com; "
            "frame-ancestors 'none';"
        )
        headers["Content-Security-Policy"] = csp

        # HSTS only when in production HTTPS
        if request.url.scheme == "https":
            headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"

        return response


class RateLimiterMiddleware(BaseHTTPMiddleware):
    """In-memory sliding window rate limiter per client IP to mitigate DoS / brute force."""

    def __init__(self, app, max_requests: int = 120, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.clients = defaultdict(list)

    async def dispatch(self, request: Request, call_next) -> Response:
        # Exempt health and metrics probes from rate limits
        if request.url.path in ("/healthz", "/readyz", "/metrics"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        window_start = now - self.window_seconds

        # Clean old timestamps
        requests = [t for t in self.clients[client_ip] if t > window_start]
        self.clients[client_ip] = requests

        if len(requests) >= self.max_requests:
            return Response(
                content='{"detail": "Rate limit exceeded. Please slow down."}',
                status_code=429,
                media_type="application/json",
                headers={"Retry-After": "60"},
            )

        self.clients[client_ip].append(now)
        return await call_next(request)
