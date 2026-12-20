import os
import time
import threading
import ipaddress
from collections import defaultdict
from fastapi import HTTPException, status
from typing import Dict, List, Optional, Tuple

_LOCK = threading.Lock()
# In-memory sliding window rate limiter: key -> list of timestamps
_ATTEMPTS: Dict[str, List[float]] = defaultdict(list)
_BLOCKS: Dict[str, float] = {}
_KEY_EXPIRY: Dict[str, float] = {}
_LAST_CLEANUP: float = 0.0

DEFAULT_MAX_TRACKED_KEYS = 10_000


def _get_max_tracked_keys() -> int:
    try:
        return max(100, int(os.getenv("RATE_LIMIT_MAX_KEYS", str(DEFAULT_MAX_TRACKED_KEYS))))
    except (TypeError, ValueError):
        return DEFAULT_MAX_TRACKED_KEYS


def _validate_ip(raw_ip: Optional[str]) -> Optional[str]:
    if not raw_ip or not isinstance(raw_ip, str):
        return None
    candidate = raw_ip.strip()
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def _extract_client_ip(headers: List[Tuple[bytes, bytes]], direct_host: Optional[str]) -> str:
    """
    Resolves client IP safely.
    Only reads X-Forwarded-For when TRUST_PROXY_HEADERS=true, selecting the hop
    just before the rightmost TRUSTED_PROXY_COUNT proxies so spoofed leftmost
    client headers cannot bypass rate limits.
    """
    trust_proxy = os.getenv("TRUST_PROXY_HEADERS", "false").strip().lower() == "true"
    if trust_proxy and headers:
        xff_raw: Optional[str] = None
        for k, v in headers:
            if k.lower() == b"x-forwarded-for":
                xff_raw = v.decode("latin-1", errors="ignore")
                break
        if xff_raw:
            hops = [h.strip() for h in xff_raw.split(",") if h.strip()]
            if hops:
                try:
                    proxy_count = max(1, int(os.getenv("TRUSTED_PROXY_COUNT", "1")))
                except (TypeError, ValueError):
                    proxy_count = 1
                idx = max(0, len(hops) - proxy_count)
                valid = _validate_ip(hops[idx])
                if valid:
                    return valid
    return _validate_ip(direct_host) or "127.0.0.1"


def get_client_ip(request) -> str:
    """Extracts the caller IP address from a FastAPI Request object."""
    raw_headers = getattr(request, "scope", {}).get("headers", []) if hasattr(request, "scope") else []
    direct_host = request.client.host if getattr(request, "client", None) and request.client.host else None
    return _extract_client_ip(raw_headers, direct_host)


def get_client_ip_from_scope(scope: dict) -> str:
    """Extracts the caller IP address from a raw ASGI HTTP scope."""
    client = scope.get("client")
    direct_host = client[0] if client and len(client) >= 1 else None
    return _extract_client_ip(scope.get("headers") or [], direct_host)


def _prune_expired_locked(now: float) -> None:
    """Removes expired blocks and attempt buckets using per-key expiry timestamps."""
    expired_blocks = [k for k, unblock in _BLOCKS.items() if now >= unblock]
    for k in expired_blocks:
        _BLOCKS.pop(k, None)

    expired_keys = [k for k, exp in _KEY_EXPIRY.items() if now >= exp]
    for k in expired_keys:
        _KEY_EXPIRY.pop(k, None)
        _ATTEMPTS.pop(k, None)

    # Defensive sweep for any keys without an expiry entry
    for k in list(_ATTEMPTS.keys()):
        if k not in _KEY_EXPIRY:
            _ATTEMPTS.pop(k, None)


def _cleanup_expired(now: float, force: bool = False) -> None:
    """Prunes expired entries periodically (or immediately when forced under load)."""
    global _LAST_CLEANUP
    if not force and now - _LAST_CLEANUP < 60:
        return
    _LAST_CLEANUP = now
    _prune_expired_locked(now)


def _enforce_capacity_locked(now: float, incoming_key: str) -> None:
    """Bounds in-memory tracker size so distributed IP floods cannot cause OOM."""
    max_keys = _get_max_tracked_keys()
    if incoming_key in _KEY_EXPIRY or len(_KEY_EXPIRY) < max_keys:
        return

    _cleanup_expired(now, force=True)
    if len(_KEY_EXPIRY) < max_keys:
        return

    # Prefer evicting oldest non-blocked keys first, then earliest-expiring keys
    evict_count = max(1, max_keys // 10)
    candidates = sorted(
        _KEY_EXPIRY.items(),
        key=lambda item: (item[0] in _BLOCKS, item[1]),
    )
    for k, _ in candidates[:evict_count]:
        _KEY_EXPIRY.pop(k, None)
        _ATTEMPTS.pop(k, None)
        _BLOCKS.pop(k, None)


def consume_rate_limit(
    key: str,
    max_requests: int = 5,
    window_seconds: int = 60,
    block_duration_seconds: int = 300,
) -> Tuple[bool, int]:
    """
    Thread-safe, memory-bounded sliding window rate limiter.
    Returns (allowed, retry_after_seconds).
    """
    now = time.time()

    with _LOCK:
        _cleanup_expired(now)

        # 1. Check if key is currently blocked
        if key in _BLOCKS:
            unblock_time = _BLOCKS[key]
            if now < unblock_time:
                return False, max(1, int(unblock_time - now))
            del _BLOCKS[key]

        # 2. Bound tracked keys before allocating a new bucket
        _enforce_capacity_locked(now, key)

        # 3. Filter out timestamps older than the window
        window_start = now - window_seconds
        valid_attempts = [t for t in _ATTEMPTS[key] if t > window_start]
        _ATTEMPTS[key] = valid_attempts

        # 4. Check threshold
        if len(valid_attempts) >= max_requests:
            unblock_at = now + block_duration_seconds
            _BLOCKS[key] = unblock_at
            _KEY_EXPIRY[key] = max(_KEY_EXPIRY.get(key, 0.0), unblock_at)
            return False, max(1, int(block_duration_seconds))

        # 5. Record new attempt and track per-key expiry
        _ATTEMPTS[key].append(now)
        _KEY_EXPIRY[key] = now + max(window_seconds, block_duration_seconds)
        return True, 0


def check_rate_limit(
    key: str,
    max_requests: int = 5,
    window_seconds: int = 60,
    block_duration_seconds: int = 300,
    detail_message: Optional[str] = None,
):
    """
    Thread-safe sliding window rate limiter with temporary lockouts.
    Used to protect authentication, telemetry, and sensitive endpoints.
    """
    allowed, remaining = consume_rate_limit(
        key,
        max_requests=max_requests,
        window_seconds=window_seconds,
        block_duration_seconds=block_duration_seconds,
    )
    if not allowed:
        msg = detail_message or f"Too many attempts. Temporary lockout active for {remaining} seconds."
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=msg,
            headers={"Retry-After": str(remaining)},
        )


def record_failed_login(identifier: str):
    """Record a failed login attempt for an IP or username."""
    check_rate_limit(
        f"login_fail:{identifier}",
        max_requests=5,
        window_seconds=60,
        block_duration_seconds=300,
        detail_message="Too many login attempts. Locked out for 300 seconds.",
    )


def check_account_lockout(identifier: str):
    """Checks whether an identifier is currently in lockout state without incrementing attempt count."""
    key = f"login_fail:{identifier}"
    now = time.time()
    with _LOCK:
        if key in _BLOCKS:
            unblock_time = _BLOCKS[key]
            if now < unblock_time:
                remaining = max(1, int(unblock_time - now))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Too many failed login attempts. Account temporarily locked for {remaining} seconds.",
                    headers={"Retry-After": str(remaining)},
                )
            del _BLOCKS[key]


def clear_rate_limit(identifier: str):
    """Reset rate limit counter on successful login."""
    key = f"login_fail:{identifier}"
    with _LOCK:
        _ATTEMPTS.pop(key, None)
        _BLOCKS.pop(key, None)
        _KEY_EXPIRY.pop(key, None)


def reset_all_rate_limits():
    """Testing helper to clear rate limiter state."""
    global _LAST_CLEANUP
    with _LOCK:
        _ATTEMPTS.clear()
        _BLOCKS.clear()
        _KEY_EXPIRY.clear()
        _LAST_CLEANUP = 0.0
