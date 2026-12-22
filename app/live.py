"""Real-time event bus: every change the portal makes is published here and pushed to open browsers over SSE.

publish() is cheap and thread-safe. Each event gets an increasing id and sits in a short ring buffer, so a browser
that reconnects with Last-Event-ID receives what it missed instead of a gap.
"""
import json
import threading
import time
from collections import deque

_cond = threading.Condition()
_buf = deque(maxlen=500)
_seq = 0
state = {"sync": {"running": False, "last": None, "next_at": None, "interval_s": None, "started_at": None}}


def publish(kind, data=None):
    """kind: news | breaking | project | calendar | idea | market | metrics | sync | sources"""
    global _seq
    with _cond:
        _seq += 1
        _buf.append((_seq, kind, json.dumps(data or {}, ensure_ascii=False, default=str)))
        _cond.notify_all()
    return _seq


def last_id():
    return _seq


def since(event_id):
    """Events newer than event_id, oldest first. None if the buffer no longer reaches back that far."""
    with _cond:
        if _buf and event_id < _buf[0][0] - 1:
            return None
        return [e for e in _buf if e[0] > event_id]


def wait(event_id, timeout):
    """Block until there is an event newer than event_id or the timeout passes; returns the new events."""
    end = time.monotonic() + timeout
    with _cond:
        while _seq <= event_id:
            left = end - time.monotonic()
            if left <= 0:
                return []
            _cond.wait(left)
        return [e for e in _buf if e[0] > event_id]


def set_sync(**kw):
    state["sync"].update(kw)
    publish("sync", state["sync"])
