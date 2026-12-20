"""One small interface to the language model, so the engine can be tested without one."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Protocol


# Each call starts a Claude process of roughly 250 MB, so only a few may run at once.
SLOTS = threading.Semaphore(int(os.environ.get("ONSAE_PARALLEL", "6")))


class LLM(Protocol):
    def complete(self, system: str, prompt: str) -> str: ...


class LLMError(RuntimeError):
    pass


class ClaudeCLI:
    """Calls Claude through the Claude Code CLI, so it runs on a Claude plan with no API key.

    Tools, MCP servers and user settings are switched off: the model only sees our two prompts.
    """

    def __init__(self, model: str = "sonnet", timeout: int = 120):
        self.model, self.timeout = model, timeout
        self.calls = 0

    def complete(self, system: str, prompt: str) -> str:
        with SLOTS, tempfile.TemporaryDirectory() as tmp:
            sys_file = Path(tmp) / "system.txt"
            sys_file.write_text(system, encoding="utf-8")
            cmd = [
                os.environ.get("CLAUDE_BIN", "claude"), "-p", "--model", self.model,
                "--tools", "", "--strict-mcp-config", "--safe-mode", "--no-session-persistence",
                "--system-prompt-file", str(sys_file), "--output-format", "json",
            ]  # fmt: skip
            try:
                run = subprocess.run(
                    cmd, input=prompt.encode("utf-8"), capture_output=True,
                    timeout=self.timeout, cwd=tmp,
                )  # fmt: skip
            except subprocess.TimeoutExpired as e:
                raise LLMError(f"no answer in {self.timeout}s") from e
        self.calls += 1
        try:
            out = json.loads(run.stdout.decode("utf-8"))
        except json.JSONDecodeError as e:
            raise LLMError(run.stderr.decode("utf-8", "replace")[:300] or "bad output") from e
        if out.get("is_error"):
            raise LLMError(str(out.get("result"))[:300])
        return out["result"]


def parse_json(text: str) -> dict:
    """Read the JSON object in a model reply, with or without a code fence around it."""
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("no JSON object in the reply")
    value = json.loads(match.group(0))
    if not isinstance(value, dict):
        raise ValueError("not a JSON object")
    return value


def ask_json(llm: LLM, system: str, prompt: str, tries: int = 2) -> dict:
    error: Exception | None = None
    for _ in range(tries):
        try:
            return parse_json(llm.complete(system, prompt))
        except (ValueError, LLMError) as e:
            error = e
    raise LLMError(f"no usable JSON after {tries} tries: {error}")
