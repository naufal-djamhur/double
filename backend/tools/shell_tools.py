import asyncio
import subprocess


async def shell_exec(task_id: str, command: str, cwd: str | None = None, timeout: int = 60, **_) -> dict:
    # asyncio.create_subprocess_shell is broken on Windows + uvicorn (SelectorEventLoop).
    # Running subprocess.run in a thread works on all platforms.
    def _run() -> dict:
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                cwd=cwd,
                timeout=timeout,
            )
            return {
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }
        except subprocess.TimeoutExpired:
            return {"returncode": -1, "stdout": "", "stderr": f"Timed out after {timeout}s"}

    return await asyncio.to_thread(_run)


SHELL_TOOLS = [
    {
        "name": "shell_exec",
        "description": "Execute a shell command and return stdout/stderr",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string"},
                "cwd": {"type": "string", "description": "Working directory"},
                "timeout": {"type": "integer", "default": 60},
            },
            "required": ["command"],
        },
        "fn": shell_exec,
    },
]
