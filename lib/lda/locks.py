"""
Lock files that make LDA scripts in one workspace wait for each other.

Agents run in parallel, each in its own process, and some of their steps must not overlap: client extension builds
share the workspace's yarn install (#286), and deploys into one fragment set update the same set in Liferay, which
rejects the second of two overlapping writes (optimistic lock, #440). `file_lock` holds a lock file while a block
runs: a second process waits for it, says once whom it waits for, takes the lock over when its holder's process has
ended or the lock is older than `stale` seconds, and fails after `timeout` seconds naming the holder and the file.
"""

import contextlib
import json
import os
import sys
import time
from pathlib import Path


class LockError(Exception):
    """A lock was held by another process for longer than the timeout."""


def _process_alive(pid):
    """Whether a process with this id runs on this machine (True when it cannot be told)."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return kernel32.GetLastError() == 5  # access denied: it exists
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _read_lock(path):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None, None
    try:
        return text, json.loads(text)
    except ValueError:
        return text, {}


def _stale(holder, path, stale):
    try:
        age = time.time() - path.stat().st_mtime
    except OSError:
        return False
    if age > stale:
        return True
    # A lock being written has no content yet; give its owner a moment
    return bool(holder) and not _process_alive(holder.get("pid"))


def _describe(holder, default):
    if not holder:
        return default
    started = time.strftime("%H:%M:%S", time.localtime(holder.get("started", 0)))
    return f"{holder.get('what', default)} (process {holder.get('pid')}, since {started})"


@contextlib.contextmanager
def file_lock(
    path, what, *, timeout, stale, noun="lock", reason="", default="another run", error=LockError, poll=2.0, log=print
):
    """
    Holds the lock file `path` while the block runs. `what` names this run for others that wait ("the deploy of
    fragment x"); `noun` names the lock in messages ("build lock"), `reason` says why runs wait ("builds in one
    workspace run one at a time"). Raises `error` after `timeout` seconds. The lock is removed when the block ends,
    also when it fails, and only if it is still this run's lock.
    """
    path = Path(path)
    content = json.dumps({"pid": os.getpid(), "what": what, "started": time.time()})
    deadline = time.time() + timeout
    waited_since = None
    while True:
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            text, holder = _read_lock(path)
            if text is None:
                continue  # released in the meantime
            if _stale(holder, path, stale):
                # Remove it only if it is still the lock judged stale (another waiter may have replaced it)
                if _read_lock(path)[0] == text:
                    with contextlib.suppress(OSError):
                        path.unlink()
                    log(f"Removed the {noun} of {_describe(holder, default)}, which no longer runs.")
                continue
            if waited_since is None:
                waited_since = time.time()
                log(f"Waiting for {_describe(holder, default)} to finish{': ' + reason if reason else ''} ...")
            if time.time() > deadline:
                raise error(  # builder-only
                    f"{_describe(holder, default)} still holds the {noun} {path} after {timeout} s. If it no longer "
                    "runs, delete that file and try again."
                ) from None
            time.sleep(poll)
            continue
        except PermissionError:
            # Windows: the file is being deleted by its owner
            if time.time() > deadline:
                raise error(f"cannot create the {noun} {path}") from None  # builder-only
            time.sleep(poll)
            continue
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
        break
    if waited_since is not None:
        log(f"Waited {time.time() - waited_since:.0f} s for {_describe(holder, default)}.")
    try:
        yield
    finally:
        if _read_lock(path)[0] == content:
            with contextlib.suppress(OSError):
                path.unlink()
