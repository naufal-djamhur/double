from collections.abc import Callable
from typing import Any


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, dict] = {}
        self._fns: dict[str, Callable] = {}

    def register(self, name: str, description: str, parameters: dict, fn: Callable) -> None:
        self._tools[name] = {"name": name, "description": description, "parameters": parameters}
        self._fns[name] = fn

    def get(self, name: str) -> Callable | None:
        return self._fns.get(name)

    def schemas(self) -> list[dict]:
        return list(self._tools.values())

    def names(self) -> list[str]:
        return list(self._tools.keys())
