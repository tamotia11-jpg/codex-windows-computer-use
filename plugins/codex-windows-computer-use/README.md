# Windows Computer Use for Codex

Local Codex plugin that exposes a Windows desktop-control MCP server. It gives Codex a virtual operator surface for tasks that need visible app interaction:

- screen metadata and cursor position
- screenshots as MCP image content, data URIs, or raw base64
- a visible high-contrast cursor overlay in screenshots
- app/window state snapshots with indexed child controls
- element-indexed click, scroll, drag, type, and set-value actions
- foreground window and top-level window metadata
- cursor movement, clicks, drag, and scroll
- text typing
- hotkeys and individual key presses

This is intentionally dependency-free. The server uses Python's standard library plus Windows APIs through `ctypes`.

## Install

1. In Codex Desktop, open Plugins.
2. Choose local plugin install.
3. Select this folder: `codex-windows-computer-use`.
4. Restart Codex if the MCP server does not appear immediately.

The plugin-managed MCP server is named `windows-computer-use`.

## Notes

- Windows privacy and desktop isolation rules still apply. Codex can only operate in the active interactive desktop session.
- The tools move the real system cursor. Keep this enabled only when you want Codex to operate visible apps.
- Screenshot output is returned as MCP image content by default so Codex can inspect the screen directly. Use `format: "dataUri"` or `format: "base64"` when you need text-only output.
- Screenshots include a visible cursor marker by default. Pass `includeCursor: false` when you need an unmodified capture.
- Coordinates are absolute virtual-screen pixels. Multi-monitor setups can have negative `x` or `y` origins.
- Screenshots use native GDI/GDI+ capture, avoiding a per-screenshot PowerShell startup delay.
- `get_app_state` is the Windows-native analogue of macOS Computer Use app state: it returns the matched window, a compact indexed control list from Win32 child windows, and a screenshot of the window region. Modern apps that do not expose child HWNDs may still require screenshot-plus-coordinate interaction.
- Element indices are refreshed by each `get_app_state` call and cached for subsequent element-targeted actions in the same MCP process.

## Tools

- `get_screen_info`: virtual screen bounds, monitors, cursor position, and active window.
- `get_cursor_position`: current cursor position.
- `screenshot`: full-screen or rectangular PNG capture with a visible cursor overlay by default.
- `get_active_window`: foreground window title, class, process id, and bounds.
- `list_windows`: visible top-level windows, optionally filtered by title.
- `list_apps`: visible desktop apps grouped by process, with their top-level windows.
- `get_app_state`: app/window screenshot plus indexed Win32 child controls.
- `focus_app`: bring a matched app/window forward.
- `move_cursor`, `click`, `perform_secondary_action`, `drag`, `scroll`: mouse control, with element-index targeting where applicable.
- `type_text`, `set_value`, `press_key`, `hotkey`, `wait`: keyboard and timing control.
- `open_start_menu`: reliable Windows Start/Search opener using `Ctrl+Esc`.

## Verify

Run the protocol smoke test:

```powershell
python .\scripts\smoke_test.py
```

Run the screenshot path too:

```powershell
python .\scripts\smoke_test.py --screenshot
```

Print startup and first-screenshot timings:

```powershell
python .\scripts\smoke_test.py --screenshot --timing
```

## Manual MCP Config

If plugin-managed MCP registration is unavailable in your Codex build, add this server manually in Codex MCP settings:

```json
{
  "mcpServers": {
    "windows-computer-use": {
      "command": "python",
      "args": ["C:/ABSOLUTE/PATH/codex-windows-computer-use/mcp/server.py"]
    }
  }
}
```
