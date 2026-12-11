"""Run slow tools (SASA, ProLIF, pKa over frames, ion RDF) off the request thread.

The browser starts a tool, gets a short id back straight away, then asks
for the state until the answer is ready. Everything is kept in this
process's memory: a restart forgets running and finished tasks, which is
fine for an app one person runs on their own machine.
"""

import secrets
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

Tool = Callable[[dict], dict]


@dataclass
class _Task:
    tool: str
    state: str = "queued"  # queued -> running -> succeeded | failed
    result: dict | None = None
    error: str | None = None


@dataclass
class TaskPool:
    """A named set of tools plus the tasks started from them.

    Attributes:
        workers: How many tools may run at the same time. These tools
            keep a CPU core busy, so a small number is best.
    """

    workers: int = 2
    _tools: dict[str, Tool] = field(default_factory=dict)
    _tasks: dict[str, _Task] = field(default_factory=dict)
    _guard: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=self.workers, thread_name_prefix="vm-task")

    def add_tool(self, name: str, fn: Tool) -> None:
        """Make `fn(params) -> result` startable under `name`."""
        self._tools[name] = fn

    def tool_names(self) -> list[str]:
        """Names that start() accepts, in alphabetical order."""
        return sorted(self._tools)

    def start(self, name: str, params: dict) -> str:
        """Queue one run of tool `name` and return the new task's id.

        Raises:
            KeyError: `name` was never added.
        """
        fn = self._tools[name]
        task_id = secrets.token_hex(6)
        task = _Task(tool=name)
        with self._guard:
            self._tasks[task_id] = task
        self._pool.submit(self._run, task, fn, params)
        return task_id

    def _run(self, task: _Task, fn: Tool, params: dict) -> None:
        task.state = "running"
        try:
            task.result = fn(params)
            task.state = "succeeded"
        except Exception as exc:  # report any tool failure to the browser
            task.error = str(exc) or type(exc).__name__
            task.state = "failed"

    def snapshot(self, task_id: str) -> dict[str, Any] | None:
        """State of one task as a JSON-ready dict, or None for an unknown id."""
        with self._guard:
            task = self._tasks.get(task_id)
        if task is None:
            return None
        out: dict[str, Any] = {"id": task_id, "tool": task.tool, "state": task.state}
        if task.state == "succeeded":
            out["result"] = task.result
        elif task.state == "failed":
            out["error"] = task.error
        return out


POOL = TaskPool()
