"""Per-request, provider-reported usage across nested tool and model calls."""
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic

current: ContextVar[dict | None] = ContextVar("reader_ai_audit", default=None)


def note(**fields):
    trace = current.get()
    if trace is not None:
        trace.update(fields)


@contextmanager
def model_call(model):
    trace = current.get()
    report = {}
    start = monotonic()
    try:
        yield report
    finally:
        if trace is not None:
            usage = report.get("usage")
            if not isinstance(usage, dict):
                usage = {}
            trace["calls"].append({
                "model": model, "ms": round((monotonic()-start)*1000),
                **{key: value if type(value) is int and value >= 0 else None for key, value in
                   ((key, usage.get(key)) for key in ("prompt_tokens", "completion_tokens", "total_tokens"))}
            })


def answered(result):
    note(answer=result.get("answer"), mode=result.get("mode"))
    return result
