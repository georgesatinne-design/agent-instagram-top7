"""Budget commun des appels Buffer, indépendant des agents et de leurs formats.

Le fichier de session ne contient que des horodatages. Le cache Actions est une
aide de continuité, pas une garantie de persistance ni un quota côté serveur.
Le transport ne répète jamais automatiquement une réponse 429.
"""
from __future__ import annotations

import datetime as dt
import fcntl
import json
import math
import os
import re
import time
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlparse

# Dernière observation 429 : run 47858149235, 2026-12-07 15:46:36 UTC.
# Délai serveur 1 137 775 s. Il s'agit d'une date minimale, pas d'une
# confirmation de rétablissement du quota. Aucun appel de sondage avant.
INITIAL_UNTIL = dt.datetime(2026, 12, 20, 19, 49, 31, tzinfo=dt.timezone.utc).timestamp()
WINDOWS = ((900, 25), (86400, 60), (2592000, 800))
MAX_WINDOW = WINDOWS[-1][0]


class BufferCooldown(RuntimeError):
    """La requête n'a pas été transmise au serveur."""


def _numeric(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value < 1e11


def load(path):
    if not path.exists():
        return {"calls": [], "blocked_until": INITIAL_UNTIL}
    state = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(state, dict) or not isinstance(state.get("calls"), list)
            or len(state["calls"]) > 10000
            or not all(_numeric(t) for t in state["calls"])
            or not _numeric(state.get("blocked_until"))):
        raise BufferCooldown("État du budget invalide : aucun appel Buffer")
    state["blocked_until"] = max(INITIAL_UNTIL, state["blocked_until"])
    return state


def save(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(state, handle, separators=(",", ":"), allow_nan=False)
    tmp.replace(path)


def _until(timestamp):
    return dt.datetime.fromtimestamp(timestamp, dt.timezone.utc).isoformat()


def reserve(path, now):
    state = load(path)
    if state["blocked_until"] > now:
        raise BufferCooldown("Buffer : suspension API jusqu’à " + _until(state["blocked_until"]))
    if any(t > now + 60 for t in state["calls"]):
        raise BufferCooldown("Horloge du budget incohérente : aucun appel Buffer")
    state["calls"] = [t for t in state["calls"] if t > now - MAX_WINDOW]
    for window, cap in WINDOWS:
        current = sorted(t for t in state["calls"] if t > now - window)
        if len(current) >= cap:
            raise BufferCooldown("Budget local atteint ; reprise après " + _until(current[-cap] + window))
    # Décompter la tentative avant l'appel, même en cas de réponse perdue.
    state["calls"].append(now)
    save(path, state)


def retry_delay(headers, now):
    raw = str(headers.get("retry-after", "")).strip()
    if raw.isdigit():
        return int(raw)
    if raw:
        try:
            when = parsedate_to_datetime(raw)
            if when.tzinfo is not None:
                return max(0, math.ceil(when.timestamp() - now))
        except (ValueError, TypeError, OverflowError):
            pass
    return None


def observe(path, response, now):
    state = load(path)
    headers = {str(k).lower(): v for k, v in (getattr(response, "headers", {}) or {}).items()}
    # RateLimit: politique, r=restant, t=secondes jusqu'au reset.
    for part in str(headers.get("ratelimit", "")).split(","):
        remaining = re.search(r"(?:^|;)\s*r\s*=\s*(\d+)", part)
        reset = re.search(r"(?:^|;)\s*t\s*=\s*(\d+)", part)
        if remaining and reset and int(remaining.group(1)) == 0:
            state["blocked_until"] = max(state["blocked_until"], now + int(reset.group(1)) + 5)
    if getattr(response, "status_code", 0) == 429:
        delay = retry_delay(headers, now)
        state["blocked_until"] = max(state["blocked_until"], now + (86400 if delay is None else delay) + 5)
    save(path, state)


def guarded_post(post, url, *args, **kwargs):
    if urlparse(url).hostname != "api.buffer.com":
        return post(url, *args, **kwargs)
    configured = os.environ.get("ILLYADERA_BUFFER_BUDGET")
    credential = os.environ.get("BUFFER_API_KEY", "")
    auth = (kwargs.get("headers") or {}).get("Authorization", "")
    # Les tests à transports injectés et clés fictives ne consomment pas le
    # budget de production, même exécutés dans le même workflow.
    live = bool(credential and auth == "Bearer " + credential)
    if not live:
        return post(url, *args, **kwargs)
    if not configured:
        if os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_REF") == "refs/heads/main":
            raise BufferCooldown("Budget partagé absent : aucun appel Buffer")
        return post(url, *args, **kwargs)
    path = Path(configured)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        reserve(path, time.time())
        response = post(url, *args, **kwargs)
        observe(path, response, time.time())
        return response
