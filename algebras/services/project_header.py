"""The platform project that Algebras API requests are recorded in.

Set with the global ``--project`` option or the ``ALGEBRAS_PROJECT_ID``
environment variable. Without either, the platform records requests in the
organization's default project.
"""

import os
from typing import Dict

PROJECT_ENV = "ALGEBRAS_PROJECT_ID"


def project_headers() -> Dict[str, str]:
    """``{"X-Project-Id": <id>}`` when a project is set, else an empty dict."""
    project_id = os.environ.get(PROJECT_ENV, "").strip()
    return {"X-Project-Id": project_id} if project_id else {}
