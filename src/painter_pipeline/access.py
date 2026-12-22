"""Optional password gate and cross-origin rules for Painter Studio, for when it is reached from the internet.

Nothing changes on your own PC: with no password set, or for requests that come straight from this machine,
the studio behaves exactly as before. When the studio sits behind a tunnel (Cloudflare Tunnel and similar), the
tunnel adds forwarding headers, and those requests must carry a session cookie obtained from ``/api/login``.

Settings (environment or .env):
  PAINTER_STUDIO_PASSWORD      turns the gate on. Pick a long one.
  PAINTER_STUDIO_ORIGINS       comma-separated web addresses allowed to call the API from another site,
                               e.g. https://paint.example.com
  PAINTER_STUDIO_COOKIE_DOMAIN optional, e.g. .example.com, to share the login between app.example.com and api.example.com
"""
from __future__ import annotations

import hashlib
import hmac
import threading
import time
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from typing import Mapping

COOKIE_NAME = "painter_session"
SESSION_DAYS = 30
MAX_FAILURES = 8
FAILURE_WINDOW_S = 600

# Headers that only a proxy or tunnel adds. A request without any of them came straight from this machine.
_PROXY_HEADERS = ("x-forwarded-for", "cf-connecting-ip", "cf-ray", "x-real-ip", "forwarded", "cf-visitor")


@dataclass
class Access:
    password: str = ""
    origins: tuple[str, ...] = ()
    cookie_domain: str = ""
    _failures: dict[str, list[float]] = field(default_factory=dict, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Access":
        origins = tuple(
            item.strip().rstrip("/")
            for item in str(env.get("PAINTER_STUDIO_ORIGINS", "")).split(",")
            if item.strip()
        )
        return cls(
            password=str(env.get("PAINTER_STUDIO_PASSWORD", "")),
            origins=origins,
            cookie_domain=str(env.get("PAINTER_STUDIO_COOKIE_DOMAIN", "")).strip(),
        )

    # ---- who needs to log in --------------------------------------------------------------------

    @property
    def enabled(self) -> bool:
        return bool(self.password)

    @staticmethod
    def is_proxied(headers: Mapping[str, str]) -> bool:
        lowered = {key.lower() for key in headers.keys()}
        return any(name in lowered for name in _PROXY_HEADERS)

    def needs_login(self, headers: Mapping[str, str]) -> bool:
        """Only forwarded (internet) requests are gated; direct requests from this PC never are."""
        return self.enabled and self.is_proxied(headers)

    # ---- the session cookie ---------------------------------------------------------------------

    def session_value(self) -> str:
        return hmac.new(self.password.encode("utf-8"), b"painter-studio-session-v1", hashlib.sha256).hexdigest()

    def has_session(self, headers: Mapping[str, str]) -> bool:
        raw = next((value for key, value in headers.items() if key.lower() == "cookie"), "")
        if not raw or not self.enabled:
            return False
        jar = SimpleCookie()
        try:
            jar.load(raw)
        except Exception:
            return False
        morsel = jar.get(COOKIE_NAME)
        return bool(morsel) and hmac.compare_digest(morsel.value, self.session_value())

    def authorized(self, headers: Mapping[str, str]) -> bool:
        return (not self.needs_login(headers)) or self.has_session(headers)

    def cookie_header(self, headers: Mapping[str, str], *, clear: bool = False) -> str:
        secure = any(key.lower() == "x-forwarded-proto" and value.lower() == "https" for key, value in headers.items())
        if not secure:  # Cloudflare also tells us in cf-visitor
            secure = any(key.lower() == "cf-visitor" and "https" in value.lower() for key, value in headers.items())
        cross_site = bool(self.origins)
        parts = [f"{COOKIE_NAME}={'' if clear else self.session_value()}", "Path=/", "HttpOnly"]
        parts.append("Max-Age=0" if clear else f"Max-Age={SESSION_DAYS * 86400}")
        if self.cookie_domain:
            parts.append(f"Domain={self.cookie_domain}")
        # Same site (app.example.com and api.example.com) works with Lax; a different site needs None, which needs Secure.
        parts.append("SameSite=None" if (cross_site and secure) else "SameSite=Lax")
        if secure:
            parts.append("Secure")
        return "; ".join(parts)

    # ---- login attempts -------------------------------------------------------------------------

    def check_password(self, attempt: str, client: str) -> tuple[bool, str]:
        """(accepted, reason). Failed attempts are counted per client and slowed down."""
        now = time.time()
        with self._lock:
            recent = [stamp for stamp in self._failures.get(client, []) if now - stamp < FAILURE_WINDOW_S]
            self._failures[client] = recent
            if len(recent) >= MAX_FAILURES:
                return False, "Too many attempts. Try again in a few minutes."
        if self.enabled and hmac.compare_digest(
            hashlib.sha256(attempt.encode("utf-8")).digest(), hashlib.sha256(self.password.encode("utf-8")).digest()
        ):
            return True, ""
        with self._lock:
            self._failures.setdefault(client, []).append(now)
        time.sleep(0.8)
        return False, "That password is not right."

    # ---- cross-origin ---------------------------------------------------------------------------

    def cors_headers(self, origin: str | None) -> dict[str, str]:
        if not origin or origin.rstrip("/") not in self.origins:
            return {}
        return {
            "Access-Control-Allow-Origin": origin.rstrip("/"),
            "Access-Control-Allow-Credentials": "true",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Max-Age": "600",
            "Vary": "Origin",
        }
