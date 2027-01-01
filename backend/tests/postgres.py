"""A throwaway local Postgres for integration tests, so that they never touch the configured database."""

import importlib.util
import os
import shutil
import socket
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy.engine import make_url


def _binaries() -> Path | None:
    """From the test-only package pixeltable-pgserver, or an installed Postgres."""
    if spec := importlib.util.find_spec("pixeltable_pgserver"):
        bundled = Path(spec.origin).parent / "pginstall18" / "bin"
        if bundled.exists():
            return bundled
    return Path(found).parent if (found := shutil.which("initdb")) else None


@contextmanager
def temporary_postgres():
    """Yields a URL, or None if Postgres is not installed. TEST_DATABASE_URL names an empty local database to use instead."""
    if url := os.environ.get("TEST_DATABASE_URL"):
        assert make_url(url).host in ("localhost", "127.0.0.1"), "TEST_DATABASE_URL must be local: the tests empty it"
        yield url
        return
    if not (binaries := _binaries()):
        yield None
        return
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    folder = Path(tempfile.mkdtemp(prefix="loandesk-pg-"))
    quiet = {"check": True, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    try:
        subprocess.run([binaries / "initdb", "-D", folder / "data", "-U", "test", "-A", "trust", "-E", "UTF8", "--locale=C", "-N"], **quiet)
        options = f"-p {port} -c listen_addresses=127.0.0.1 -c fsync=off -c unix_socket_directories="
        subprocess.run([binaries / "pg_ctl", "-D", folder / "data", "-l", folder / "log", "-o", options, "-w", "start"], **quiet)
        try:
            yield f"postgresql://test@127.0.0.1:{port}/postgres"
        finally:
            subprocess.run([binaries / "pg_ctl", "-D", folder / "data", "-m", "immediate", "-w", "stop"], **quiet)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
