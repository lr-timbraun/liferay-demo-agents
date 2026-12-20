"""Whether Liferay answers through LDM's proxy, and waiting until it does.

`ldm run` reports Liferay ready before the container's health check passes, and LDM's proxy (Traefik) routes the
host to the container only after that: until then every request gets the proxy's `404 page not found`. On a fresh
instance the first request also runs Liferay's built-in site initializers, which took more than 10 minutes on
2026.Q4.3 (#523). The home page answers a guest with 200 once Liferay is routed; the headless APIs answer a guest
with 403, so they can't tell.
"""

import time
import urllib.error
import urllib.request

from lda import tls

# How long a fresh instance may take to answer after `ldm run` (site initializers included)
BOOT_WAIT = 1800
INTERVAL = 10


def status(url):
    """The HTTP status of a GET without credentials, or None when nothing answers."""
    request = urllib.request.Request(url, headers={"User-Agent": "lda-reachability-check"})
    try:
        with urllib.request.urlopen(request, timeout=60, context=tls.context_for(url)) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except (urllib.error.URLError, OSError):
        return None


def wait(url, timeout=BOOT_WAIT, interval=INTERVAL, probe=None):
    """(status, seconds waited): asks `url` until it answers 200 or `timeout` seconds have passed. `probe` replaces
    status() (tests)."""
    probe = probe or status
    start = time.time()
    code = probe(url)
    while code != 200 and time.time() - start < timeout:
        time.sleep(interval)
        code = probe(url)
    return code, int(time.time() - start)
