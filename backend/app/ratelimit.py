import threading
import time

# A small sliding-window limiter for the unauthenticated email paths (sign up, verification
# codes, password resets). Without it one address can spray verification codes at many
# inboxes and burn the sending domain's reputation, or create accounts without limit.
#
# State is in memory, like LOGIN_FAILS in routes/auth.py: it resets when the process
# restarts and it is per process, which matches the single-worker deployment. If the API
# ever runs more than one worker or host, these buckets have to move to shared storage
# (database or Redis) or every limit multiplies by the number of processes.

BUCKETS = {}
LOCK = threading.Lock()
# Buckets for addresses that stopped coming are dropped once the table grows past this,
# so a spray from many addresses cannot grow memory without bound.
SWEEP_AT = 5000
# No window is longer than a day, so anything older than that is dead weight.
MAX_WINDOW = 86400


def _recent(key, window, now):
    stamps = [stamp for stamp in BUCKETS.get(key, []) if now - stamp < window]
    if stamps:
        BUCKETS[key] = stamps
    else:
        BUCKETS.pop(key, None)
    return stamps


def _sweep(now):
    if len(BUCKETS) <= SWEEP_AT:
        return
    for key in list(BUCKETS):
        _recent(key, MAX_WINDOW, now)


def retry_after(key, limit, window, now=None):
    """Seconds until one more event fits under the limit, or 0 if it fits now.
    Only looks; it does not count the event. A limit of 0 means no limit."""
    if limit <= 0:
        return 0
    now = time.time() if now is None else now
    with LOCK:
        stamps = _recent(key, window, now)
        if len(stamps) < limit:
            return 0
        return max(1, int(stamps[0] + window - now) + 1)


def reserve(key, limit, window, now=None):
    """Count one event if it fits under the limit. Returns (retry_after, stamp):
    retry_after is 0 when the event was counted, and stamp identifies the counted
    event so release() can give the slot back. Checking and counting happen under
    one lock, so parallel requests cannot all pass before any of them is counted.
    A limit of 0 means no limit and counts nothing."""
    if limit <= 0:
        return 0, None
    now = time.time() if now is None else now
    with LOCK:
        _sweep(now)
        stamps = _recent(key, window, now)
        if len(stamps) >= limit:
            return max(1, int(stamps[0] + window - now) + 1), None
        stamps.append(now)
        BUCKETS[key] = stamps
        return 0, now


def release(key, stamp):
    """Give back a slot counted by reserve(), for example when the request turns
    out not to create an account after all."""
    if stamp is None:
        return
    with LOCK:
        stamps = BUCKETS.get(key, [])
        if stamp in stamps:
            stamps.remove(stamp)
        if stamps:
            BUCKETS[key] = stamps
        else:
            BUCKETS.pop(key, None)
