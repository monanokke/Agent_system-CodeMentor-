"""Run one Python stdin/stdout case in a disposable Linux container."""

import json
import os
import selectors
import subprocess
import tempfile
import time
import uuid

IMAGE = "python:3.12-alpine"
LIMIT = 8192
BOOT = """
import json, resource, sys
for kind, limit in [(resource.RLIMIT_AS,134217728),(resource.RLIMIT_CPU,2),
                    (resource.RLIMIT_NPROC,1),(resource.RLIMIT_NOFILE,32),
                    (resource.RLIMIT_CORE,0)]:
    resource.setrlimit(kind,(limit,limit))
code=json.loads(sys.stdin.buffer.readline())
exec(compile(code,'solution.py','exec'), {'__name__':'__main__'})
"""


def run_python(code, stdin):
    name = "mentor-" + uuid.uuid4().hex
    command = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        name,
        "-i",
        "--network=none",
        "--read-only",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=16",
        "--memory=128m",
        "--log-driver=none",
        IMAGE,
        "python",
        "-I",
        "-B",
        "-c",
        BOOT,
    ]
    with tempfile.TemporaryFile() as source, selectors.DefaultSelector() as selector:
        source.write((json.dumps(code) + "\n" + stdin).encode())
        source.seek(0)
        with subprocess.Popen(
            command, stdin=source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        ) as proc:
            selector.register(proc.stdout, selectors.EVENT_READ)
            deadline = time.monotonic() + 8
            output = bytearray()
            try:
                while selector.select(max(0, deadline - time.monotonic())):
                    chunk = os.read(proc.stdout.fileno(), LIMIT + 1)
                    if not chunk:
                        break
                    output.extend(chunk)
                    if len(output) > LIMIT:
                        return "", "Превышен лимит вывода"
                else:
                    return "", "Истекло время выполнения"
                status = proc.wait(timeout=max(0, deadline - time.monotonic()))
                if status in (125, 126, 127):
                    raise RuntimeError("Проверьте Docker и наличие образа " + IMAGE)
                return output.decode(errors="replace"), (
                    f"Код завершения {status}" if status else None
                )
            except subprocess.TimeoutExpired:
                return "", "Истекло время выполнения"
            finally:
                if proc.poll() is None:
                    proc.kill()
                    subprocess.run(
                        ["docker", "rm", "-f", name],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=5,
                        check=False,
                    )
