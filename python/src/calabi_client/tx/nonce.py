"""Nonces: unique per signer, by convention the current unix time in ms."""

import threading
import time

_lock = threading.Lock()
_last = 0


def next_nonce() -> int:
    """The current unix time in milliseconds, or one more than the previous
    nonce of this process when the clock has not moved past it.

    Nonces are per signer. The chain keeps a signer's last 100 and refuses one
    more than a day from the block time. Several processes that sign with the
    same key must not rely on this counter alone.
    """
    global _last
    now = time.time_ns() // 1_000_000
    with _lock:
        _last = max(now, _last + 1)
        return _last


def unix_ms() -> int:
    return time.time_ns() // 1_000_000
