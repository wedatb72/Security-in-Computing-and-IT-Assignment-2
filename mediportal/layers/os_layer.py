"""Operating system layer controls (Week 5).

The device health check runs the system ping program without a shell. The
host is passed as a single argument in a list, so shell metacharacters such as
; | && $( ) and backticks are never interpreted (attack 3). This follows the
security considerations of the Python subprocess documentation.

Further controls on this layer:
    * argument injection guard: a host may not start with "-", so it cannot be
      read as a command-line option of ping
    * the absolute path of ping is resolved once, so a manipulated PATH
      cannot substitute another program
    * the child process gets a minimal environment and a hard timeout
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

PING = shutil.which("ping")
MINIMAL_ENV = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "C"}


def safe_ping(host: str, work_dir: Path, timeout: float = 5.0) -> str:
    """Ping one host without invoking a shell and return the program output."""
    if not host or host.startswith("-"):
        return "Rejected: host must not be empty or start with '-'."
    if PING is None:
        return "Rejected: ping is not available on this system."
    try:
        result = subprocess.run(
            [PING, "-c", "1", host],
            shell=False,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=work_dir,
            env=MINIMAL_ENV,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return f"Device did not respond within {timeout:.0f} seconds."
    return (result.stdout + result.stderr).strip()
