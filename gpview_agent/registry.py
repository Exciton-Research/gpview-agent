"""Tool registry. Each tool registers a name, a specialist, a schema, and a handler."""

from __future__ import annotations

import json
from typing import Any, Callable
from numpy.linalg import LinAlgError


class ToolError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def ok(payload: dict[str, Any]) -> dict[str, Any]:
    payload.setdefault("ok", True)
    return payload


def fail(message: str) -> dict[str, Any]:
    return {"ok": False, "error": message}


Handler = Callable[[dict[str, Any]], dict[str, Any]]


class Registry:
    def __init__(self) -> None:
        self._tools: dict[str, dict[str, Any]] = {}

    def register(
        self,
        name: str,
        specialist: str,
        description: str,
        parameters: dict[str, Any],
        handler: Handler,
    ) -> None:
        self._tools[name] = {
            "name": name,
            "specialist": specialist,
            "description": description,
            "parameters": parameters,
            "handler": handler,
        }

    def names(self, specialist: str | None = None) -> list[str]:
        items = self._tools.values()
        if specialist is not None:
            items = [item for item in items if item["specialist"] == specialist]
        return sorted(item["name"] for item in items)

    def definitions(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": item["name"],
                    "description": item["description"],
                    "parameters": item["parameters"],
                },
            }
            for item in self._tools.values()
        ]

    def schema(self, name: str) -> dict[str, Any]:
        item = self._tools[name]
        return {
            "name": item["name"],
            "description": item["description"],
            "parameters": item["parameters"],
        }

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        item = self._tools.get(name)
        if item is None:
            return fail(f"unknown tool {name}")
        try:
            from gpview_agent.workspace import guard_arguments

            guard_arguments(arguments)
            result = item["handler"](arguments)
        except ToolError as exc:
            return fail(exc.message)
        except (OSError, ValueError, KeyError, IndexError, ZeroDivisionError, LinAlgError) as exc:
            return fail(str(exc))
        if not isinstance(result, dict):
            return fail(f"{name} returned a non-object")
        return result

    def dispatch_json(self, name: str, arguments: dict[str, Any]) -> str:
        return json.dumps(self.call(name, arguments))


registry = Registry()
