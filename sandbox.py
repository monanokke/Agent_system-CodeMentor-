"""Execute the teaching subset of Python in an isolated Monty worker."""

from io import StringIO

from pydantic_monty import Monty, MontyRuntimeError, MontySyntaxError

LIMIT = 8192


def run_python(code, stdin):
    source = StringIO(stdin, newline=None)
    parts = []
    size = 0

    def write(stream, text):
        nonlocal size
        size += len(text.encode())
        if size > LIMIT:
            raise OverflowError("Превышен лимит вывода")
        if stream == "stdout":
            parts.append(text)

    def read(prompt=""):
        if prompt:
            write("stdout", str(prompt))
        line = source.readline()
        if not line:
            raise EOFError
        return line.removesuffix("\n")

    limits = {
        "max_memory": 128 * 1024 * 1024,
        "max_feed_duration_secs": 2.0,
        "max_recursion_depth": 500,
    }
    try:
        with (
            Monty(max_processes=1, request_timeout=6) as pool,
            pool.checkout(limits=limits) as session,
        ):
            session.feed_run(
                code + "\npass", external_lookup={"input": read}, print_callback=write
            )
    except (MontyRuntimeError, MontySyntaxError, OverflowError) as exc:
        return "", str(exc)[:400]
    return "".join(parts), None
