"""Transport commun : reprises de lecture bornées, aucune répétition de mutation."""
import re
import time
from urllib.parse import urlparse

import requests

TRANSIENT = {408, 429, 500, 502, 503, 504}


def read_request(request, *args, attempts=2, pause=time.sleep, stop_on_rate_limit=False, **kwargs):
    if not 1 <= attempts <= 3:
        raise ValueError("Nombre de tentatives invalide")
    for i in range(attempts):
        try:
            response = request(*args, **kwargs)
        except (requests.Timeout, requests.ConnectionError):
            if i + 1 == attempts:
                raise
            pause(1 + i)
            continue
        status = getattr(response, "status_code", 200)
        if (stop_on_rate_limit and status == 429) or status not in TRANSIENT or i + 1 == attempts:
            return response
        headers = {str(k).lower(): v for k, v in (getattr(response, "headers", {}) or {}).items()}
        delay = headers.get("retry-after")
        if delay is not None:
            try:
                delay = float(delay)
            except (ValueError, TypeError):
                return response
            if not 0 <= delay <= 5:
                return response
        else:
            delay = 1 + i
        if hasattr(response, "close"):
            response.close()
        pause(delay)


def graphql_request(post, url, *, query, **kwargs):
    from buffer_budget import guarded_post

    def send(target, **kw):
        return guarded_post(post, target, **kw)

    # Seules les opérations de lecture explicitement nommées sont réessayées.
    clean = query.strip()
    if re.match(r"^query\s+[A-Za-z_]", clean) and not re.search(r"\b(?:mutation|subscription)\b", clean):
        return read_request(send, url, stop_on_rate_limit=urlparse(url).hostname == "api.buffer.com", **kwargs)
    return send(url, **kwargs)
