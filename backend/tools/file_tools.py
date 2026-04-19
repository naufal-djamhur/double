import os
from pathlib import Path


async def file_read(task_id: str, path: str, **_) -> str:
    return Path(path).read_text(encoding="utf-8")


async def file_write(task_id: str, path: str, content: str, **_) -> str:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"Written {len(content)} bytes to {path}"


async def file_list(task_id: str, directory: str = ".", **_) -> list[str]:
    return [str(p) for p in Path(directory).rglob("*") if p.is_file()]


FILE_TOOLS = [
    {
        "name": "file_read",
        "description": "Read the contents of a file",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "File path to read"}},
            "required": ["path"],
        },
        "fn": file_read,
    },
    {
        "name": "file_write",
        "description": "Write content to a file, creating directories as needed",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
        "fn": file_write,
    },
    {
        "name": "file_list",
        "description": "List all files in a directory recursively",
        "parameters": {
            "type": "object",
            "properties": {"directory": {"type": "string", "default": "."}},
        },
        "fn": file_list,
    },
]
