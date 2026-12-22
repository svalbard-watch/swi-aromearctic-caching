"""The job's heartbeat: one GET to a monitoring URL after a successful run.

A monitoring service (an uptime check that expects a ping every N minutes) then raises an alert
when the job stops updating, even if it fails before writing anything and leaves the old
forecast online. Same behaviour as SWI_SEAICE_MONITORING_ENDPOINT in swi-mapcache-seaice.
"""

import os
import urllib.error
import urllib.request

from loguru import logger

MONITORING_ENV = "SWI_AAFORECAST_MONITORING_ENDPOINT"
TIMEOUT_SECONDS = 10


def ping_monitoring(env=MONITORING_ENV):
    """GET the URL in `env`, if set. A failed ping is logged and never fails the job."""
    endpoint = os.getenv(env)
    if not endpoint:
        logger.warning(f"{env} is not set, no heartbeat sent")
        return None
    if not endpoint.startswith(("https://", "http://")):
        logger.error(f"{env} is not an http(s) URL, no heartbeat sent")
        return None
    try:
        with urllib.request.urlopen(endpoint, timeout=TIMEOUT_SECONDS) as response:
            status = response.status
    except urllib.error.HTTPError as error:
        status = error.code
    except (urllib.error.URLError, OSError) as error:
        logger.error(
            f"Heartbeat to the monitoring endpoint failed: {error.__class__.__name__}"
        )
        return None
    logger.info(f"Heartbeat sent, the monitoring endpoint answered {status}")
    return status
