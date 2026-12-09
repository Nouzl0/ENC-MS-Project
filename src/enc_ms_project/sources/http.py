"""Small HTTP helpers with retries (stdlib only)."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from ..config import USER_AGENT


def _open(req, timeout, tries=4):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            code = getattr(e, "code", None)
            if code is not None and code < 500 and code != 429:
                raise
            if attempt == tries - 1:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def get_bytes(url, params=None, timeout=120):
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    return _open(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout)


def get_json(url, params=None, timeout=120):
    data = json.loads(get_bytes(url, params, timeout))
    if isinstance(data, dict) and "error" in data:
        raise RuntimeError(f"{url}: {data['error']}")
    return data


def post_form_json(url, form, timeout=300):
    body = urllib.parse.urlencode(form).encode()
    req = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT})
    return json.loads(_open(req, timeout))
