"""Execute the teaching subset of Python in an isolated Monty worker."""

import ast
from io import StringIO

from pydantic_monty import Monty, MontyError, MontyRuntimeError, MontySyntaxError

LIMIT = 8192


class SandboxError(RuntimeError):
    """Execution environment unavailable or missing a required capability."""


class StdinCalls(ast.NodeTransformer):
    """Only bridge explicit read calls. Never expose the host sys module."""

    def visit_Call(self, node):
        self.generic_visit(node)
        f = node.func
        if (
            isinstance(f, ast.Attribute)
            and isinstance(f.value, ast.Attribute)
            and f.value.attr == "stdin"
            and isinstance(f.value.value, ast.Name)
            and f.value.value.id == "sys"
            and f.attr in ("read", "readline", "readlines")
        ):
            node.func = ast.Name(id="mentor_stdin_" + f.attr, ctx=ast.Load())
        return node


def adapt(code):
    if "stdin" not in code:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    return ast.unparse(StdinCalls().visit(tree))


def run_python(code, stdin):
    # A blank example represents one empty input line, not immediate EOF.
    source = StringIO(stdin if stdin else "\n", newline=None)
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
                adapt(code) + "\npass",
                external_lookup={
                    "input": read,
                    "mentor_stdin_read": source.read,
                    "mentor_stdin_readline": source.readline,
                    "mentor_stdin_readlines": source.readlines,
                },
                print_callback=write,
            )
    except (MontyRuntimeError, MontySyntaxError, OverflowError) as exc:
        if "module 'sys' has no attribute" in str(exc) or "NotImplementedError:" in str(
            exc
        ):
            raise SandboxError(str(exc)[:160]) from exc
        return "", str(exc)[:400]
    except (OSError, TimeoutError, MontyError) as exc:
        raise SandboxError("Monty недоступен") from exc
    return "".join(parts), None
