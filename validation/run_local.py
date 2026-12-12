"""Start disposable loopback PostgreSQL and Milvus Lite for the vector acceptance test."""

import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from importlib.util import find_spec

from milvus_lite.server import Server


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    bin_dir = Path(find_spec("pgserver").origin).parent / "pginstall" / "bin"
    with TemporaryDirectory() as folder:
        pg = Path(folder) / "pg"
        pg_port = port()
        subprocess.run(
            [
                bin_dir / "initdb",
                "-D",
                pg,
                "--auth-host=trust",
                "--auth-local=trust",
                "--locale=C",
                "--encoding=UTF8",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        ctl = [bin_dir / "pg_ctl", "-D", pg]
        subprocess.run(
            [*ctl, "-l", str(pg / "server.log"), "-o", f"-k '' -h 127.0.0.1 -p {pg_port}", "start"],
            check=True,
        )
        try:
            address = f"127.0.0.1:{port()}"
            server = Server(str(Path(folder) / "check.db"), address)
            if not server.init() or not server.start():
                raise RuntimeError("Milvus Lite failed to start")
            try:
                env = dict(
                    os.environ,
                    VALIDATION_DATABASE_URL=f"postgresql+psycopg://127.0.0.1:{pg_port}/postgres",
                    VALIDATION_MILVUS_URI=f"http://{address}",
                    DATABASE_URL="sqlite://",
                    MILVUS_URI=f"http://{address}",
                    MILVUS_TOKEN="",
                    SEMANTIC_MIN_COSINE="0.35",
                )
                return subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "pytest",
                        "-q",
                        str(Path(__file__).with_name("test_vector_stack.py")),
                    ],
                    env=env,
                ).returncode
            finally:
                server.stop()
        finally:
            subprocess.run([*ctl, "stop"], check=True)


if __name__ == "__main__":
    raise SystemExit(main())
