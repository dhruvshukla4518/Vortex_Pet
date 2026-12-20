"""AST-guarded isolated Python sandbox executor confined strictly to workspace/sandbox/."""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from security.policy import validate_path_within

SAFE_IMPORTS = frozenset(
    {
        "math",
        "statistics",
        "json",
        "datetime",
        "collections",
        "re",
        "itertools",
        "csv",
        "decimal",
    }
)

FORBIDDEN_CALL_NAMES = frozenset(
    {
        "eval",
        "exec",
        "compile",
        "__import__",
        "open",
        "getattr",
        "setattr",
        "delattr",
        "globals",
        "locals",
        "vars",
        "dir",
        "breakpoint",
        "input",
    }
)


@dataclass(slots=True)
class SandboxResult:
    success: bool
    exit_code: int
    stdout: str
    stderr: str
    created_files: list[str] = field(default_factory=list)
    violations: list[str] = field(default_factory=list)


def validate_python_ast(code: str) -> tuple[bool, list[str]]:
    """Reject unsafe imports, dunder escapes, file/network/OS calls via Python AST."""
    violations: list[str] = []
    if len(code.strip()) == 0:
        return False, ["Sandbox code cannot be empty."]
    if len(code) > 12000:
        return False, ["Sandbox snippet exceeds 12,000-character limit."]

    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        return False, [f"Syntax error at line {exc.lineno}: {exc.msg}"]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_pkg = alias.name.split(".")[0]
                if root_pkg not in SAFE_IMPORTS:
                    violations.append(f"Blocked import '{alias.name}'")
        elif isinstance(node, ast.ImportFrom):
            mod = (node.module or "").split(".")[0]
            if mod not in SAFE_IMPORTS:
                violations.append(f"Blocked from-import '{node.module}'")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") and node.attr.endswith("__"):
                violations.append(f"Blocked dunder attribute access '{node.attr}'")
        elif isinstance(node, ast.Name):
            if node.id.startswith("__") and node.id.endswith("__"):
                violations.append(f"Blocked dunder identifier '{node.id}'")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALL_NAMES:
                violations.append(f"Blocked builtin call '{node.func.id}()'")
            elif isinstance(node.func, ast.Attribute) and node.func.attr in {
                "system",
                "popen",
                "run",
                "Popen",
                "unlink",
                "rmdir",
                "rmtree",
            }:
                violations.append(f"Blocked dangerous method call '.{node.func.attr}()'")

    return len(violations) == 0, violations


class PythonSandboxExecutor:
    """Executes validated snippets under isolated mode (`python -I`) inside sandbox directory."""

    def __init__(self, sandbox_dir: Path, timeout_seconds: int = 8) -> None:
        self._sandbox_dir = sandbox_dir.resolve()
        self._sandbox_dir.mkdir(parents=True, exist_ok=True)
        self._timeout = max(1, min(15, timeout_seconds))

    def execute(self, code: str) -> SandboxResult:
        ok, violations = validate_python_ast(code)
        if not ok:
            return SandboxResult(False, -1, "", "", [], violations)

        run_id = uuid.uuid4().hex[:10]
        script_path = self._sandbox_dir / f"_sandbox_run_{run_id}.py"
        path_ok, resolved_script, msg = validate_path_within(script_path, [self._sandbox_dir])
        if not path_ok or resolved_script is None:
            return SandboxResult(False, -1, "", msg, [], [msg])

        harness = (
            "import math, statistics, json, datetime, collections, re, itertools, csv, decimal\n"
            "import builtins as _b\n"
            "_SAFE_MODS = " + repr(sorted(SAFE_IMPORTS)) + "\n"
            "_orig_import = _b.__import__\n"
            "def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):\n"
            "    if name.split('.')[0] not in _SAFE_MODS:\n"
            "        raise ImportError(f'Sandbox blocked import: {name}')\n"
            "    return _orig_import(name, globals, locals, fromlist, level)\n"
            "_b.__import__ = _guarded_import\n"
            "_b.open = None\n"
            "_b.eval = None\n"
            "_b.exec = None\n" + code + "\n"
        )
        resolved_script.write_text(harness, encoding="utf-8")

        before_files = {p.name for p in self._sandbox_dir.iterdir() if p.is_file()}
        minimal_env = {
            "PYTHONUTF8": "1",
            "PATH": os.environ.get("PATH", ""),
            "SystemRoot": os.environ.get("SystemRoot", "C:\\Windows"),
        }

        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(resolved_script)],
                cwd=str(self._sandbox_dir),
                capture_output=True,
                text=True,
                timeout=self._timeout,
                env=minimal_env,
                check=False,
            )
            after_files = {p.name for p in self._sandbox_dir.iterdir() if p.is_file()}
            new_artifacts = [
                str(self._sandbox_dir / name)
                for name in sorted(after_files - before_files)
                if not name.startswith("_sandbox_run_")
            ]
            return SandboxResult(
                success=proc.returncode == 0,
                exit_code=proc.returncode,
                stdout=(proc.stdout or "")[:8000],
                stderr=(proc.stderr or "")[:4000],
                created_files=new_artifacts,
                violations=[],
            )
        except subprocess.TimeoutExpired:
            return SandboxResult(False, -1, "", f"Sandbox timed out after {self._timeout}s.", [], ["Timeout"])
        finally:
            try:
                resolved_script.unlink(missing_ok=True)
            except Exception:
                pass
