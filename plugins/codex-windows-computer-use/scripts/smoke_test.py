#!/usr/bin/env python3
"""Small JSON-RPC smoke test for the Windows Computer Use MCP server."""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "mcp" / "server.py"


class McpClient:
    def __init__(self) -> None:
        self.proc: subprocess.Popen[str] | None = None
        self.next_id = 1

    def __enter__(self) -> "McpClient":
        self.proc = subprocess.Popen(
            [sys.executable, str(SERVER)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        return self

    def __exit__(self, *_exc: object) -> None:
        if self.proc is None:
            return
        if self.proc.stdin:
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if self.proc is None or self.proc.stdin is None or self.proc.stdout is None:
            raise RuntimeError("MCP client is not running")
        request_id = self.next_id
        self.next_id += 1
        payload = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            payload["params"] = params
        self.proc.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            stderr = self.proc.stderr.read() if self.proc.stderr else ""
            raise RuntimeError(f"server exited before responding; stderr={stderr!r}")
        response = json.loads(line)
        if "error" in response:
            raise RuntimeError(response["error"])
        return response["result"]

    def notify(self, method: str) -> None:
        if self.proc is None or self.proc.stdin is None:
            raise RuntimeError("MCP client is not running")
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method}) + "\n")
        self.proc.stdin.flush()


def content_json(result: dict[str, Any]) -> Any:
    for item in result.get("content", []):
        if item.get("type") == "text":
            return json.loads(item["text"])
    raise AssertionError("tool result did not include text JSON content")


def call_tool(client: McpClient, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    result = client.request("tools/call", {"name": name, "arguments": arguments or {}})
    assert result.get("isError") is False, result
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--screenshot",
        action="store_true",
        help="Also capture and validate a PNG screenshot region around the cursor.",
    )
    parser.add_argument(
        "--timing",
        action="store_true",
        help="Print MCP startup, tool-list, and first-screenshot timings.",
    )
    args = parser.parse_args()

    startup_started = time.perf_counter()
    startup_ms = 0.0
    tools_list_ms = 0.0
    first_screenshot_ms: float | None = None
    with McpClient() as client:
        initialized = client.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "windows-computer-use-smoke", "version": "0.1.0"},
            },
        )
        assert initialized["serverInfo"]["name"] == "windows-computer-use"
        client.notify("notifications/initialized")
        startup_ms = (time.perf_counter() - startup_started) * 1000

        tools_list_started = time.perf_counter()
        listed = client.request("tools/list")
        tool_names = {tool["name"] for tool in listed["tools"]}
        tools_list_ms = (time.perf_counter() - tools_list_started) * 1000
        expected = {
            "get_screen_info",
            "get_cursor_position",
            "screenshot",
            "get_active_window",
            "list_windows",
            "list_apps",
            "get_app_state",
            "focus_app",
            "move_cursor",
            "click",
            "perform_secondary_action",
            "drag",
            "scroll",
            "type_text",
            "set_value",
            "press_key",
            "hotkey",
            "open_start_menu",
            "wait",
        }
        missing = expected - tool_names
        assert not missing, f"missing tools: {sorted(missing)}"
        forbidden_top_level_schema_keys = {"oneOf", "anyOf", "allOf", "enum", "not"}
        for tool in listed["tools"]:
            schema = tool["inputSchema"]
            assert schema.get("type") == "object", f"{tool['name']} schema must be a top-level object"
            forbidden = forbidden_top_level_schema_keys & schema.keys()
            assert not forbidden, f"{tool['name']} schema has forbidden top-level keys: {sorted(forbidden)}"

        screen_info = content_json(call_tool(client, "get_screen_info"))
        assert screen_info["virtualScreen"]["width"] > 0
        assert screen_info["virtualScreen"]["height"] > 0
        assert isinstance(screen_info["monitors"], list)
        assert "cursor" in screen_info

        active = content_json(call_tool(client, "get_active_window"))
        assert "hwnd" in active

        windows = content_json(call_tool(client, "list_windows", {"limit": 5}))
        assert isinstance(windows["windows"], list)

        apps = content_json(call_tool(client, "list_apps", {"limit": 5}))
        assert isinstance(apps["apps"], list)

        app_state_result = call_tool(
            client,
            "get_app_state",
            {"includeScreenshot": False, "maxElements": 10},
        )
        app_state = app_state_result["structuredContent"]
        assert "window" in app_state
        assert isinstance(app_state["elements"], list)
        assert app_state["elements"]
        assert app_state["elements"][0]["elementIndex"] == 0

        if args.screenshot:
            screen = screen_info["virtualScreen"]
            cursor = screen_info["cursor"]
            width = min(96, screen["width"])
            height = min(96, screen["height"])
            x = max(screen["x"], min(cursor["x"] - width // 2, screen["x"] + screen["width"] - width))
            y = max(screen["y"], min(cursor["y"] - height // 2, screen["y"] + screen["height"] - height))
            region = {"x": x, "y": y, "width": width, "height": height}

            first_screenshot_started = time.perf_counter()
            image_result = call_tool(client, "screenshot", region)
            first_screenshot_ms = (time.perf_counter() - first_screenshot_started) * 1000
            image = next(item for item in image_result["content"] if item.get("type") == "image")
            metadata = next(json.loads(item["text"]) for item in image_result["content"] if item.get("type") == "text")
            image_png = base64.b64decode(image["data"])
            assert image["mimeType"] == "image/png"
            assert image_png.startswith(b"\x89PNG\r\n\x1a\n")
            assert metadata["cursorOverlay"] is True
            assert metadata["cursorOverlayVisible"] is True

            shot = content_json(call_tool(client, "screenshot", {**region, "format": "base64"}))
            png = base64.b64decode(shot["base64"])
            assert png.startswith(b"\x89PNG\r\n\x1a\n")
            assert shot["bytes"] == len(png)
            assert shot["cursorOverlay"] is True
            assert shot["cursorOverlayVisible"] is True

            state_image_result = call_tool(
                client,
                "get_app_state",
                {"includeScreenshot": True, "maxElements": 5},
            )
            state_image = next(item for item in state_image_result["content"] if item.get("type") == "image")
            state_png = base64.b64decode(state_image["data"])
            assert state_image["mimeType"] == "image/png"
            assert state_png.startswith(b"\x89PNG\r\n\x1a\n")
            assert state_image_result["structuredContent"]["screenshot"]["bytes"] == len(state_png)

    if args.timing:
        print(f"startup_initialize_ms={startup_ms:.1f}")
        print(f"tools_list_ms={tools_list_ms:.1f}")
        if first_screenshot_ms is not None:
            print(f"first_screenshot_ms={first_screenshot_ms:.1f}")

    print("windows-computer-use smoke test passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
