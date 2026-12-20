from __future__ import annotations

import errno
import os
import time
from pathlib import Path


_RETRY_ERRNOS = {errno.EACCES, errno.EPERM, errno.EBUSY}


def atomic_write_bytes(
    path: Path,
    data: bytes,
    *,
    attempts: int = 20,
    base_delay_s: float = 0.01,
    max_delay_s: float = 0.1,
) -> None:
    """Write via temp+rename, retrying transient Windows shared-file denials.

    On a Windows bind mount, the host viewer can briefly hold the previous file
    open while the container replaces it. The read is short, so retrying the
    rename succeeds without exposing a partially written JSON/JPEG file.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    last_error: OSError | None = None
    for attempt in range(max(1, attempts)):
        try:
            temporary.write_bytes(data)
            os.replace(temporary, path)
            return
        except OSError as exc:
            retryable = isinstance(exc, PermissionError) or exc.errno in _RETRY_ERRNOS
            if not retryable:
                raise
            last_error = exc
            if attempt + 1 >= attempts:
                break
            time.sleep(min(max_delay_s, base_delay_s * (attempt + 1)))
    assert last_error is not None
    raise PermissionError(
        last_error.errno,
        f"atomic write to {path} failed after {attempts} attempts: {last_error}",
        str(temporary),
        str(path),
    ) from last_error

