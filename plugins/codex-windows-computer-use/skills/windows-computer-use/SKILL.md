# Windows Computer Use

Use this skill when the user asks Codex to control visible Windows desktop apps, click through a GUI, inspect what is on screen, type into an app, test a local app visually, or perform work that has no reliable API.

## Operating Rules

- Prefer direct APIs, CLI tools, files, or app connectors when they are available and safer.
- Use the computer-use tools for visible UI work: app/window state inspection, screenshots, indexed element actions, cursor movement, clicking, dragging, scrolling, typing, and hotkeys.
- Before changing important user data in a GUI, pause if the action is destructive, irreversible, or ambiguous.
- Keep actions small and observable: inspect the screen, act, then inspect again.
- Do not ask the user to manually perform a UI step unless permissions, login, 2FA, or OS security prompts block automation.

## Tool Workflow

1. Call `list_apps` or `get_screen_info` to understand available apps, monitor size, cursor position, and the active window.
2. Prefer `get_app_state` for a target app/window before interacting. It returns a screenshot plus indexed child controls, similar to macOS Computer Use's app-state workflow.
3. Use `click`, `perform_secondary_action`, `scroll`, `drag`, `type_text`, or `set_value` with `app`/`hwnd` plus `elementIndex` when the desired control appears in `get_app_state`.
4. Fall back to `screenshot`, `move_cursor`, and coordinate actions when a modern Windows app does not expose useful child controls.
5. Recheck with `get_app_state` or `screenshot` after state-changing actions; screenshots show a visible cursor overlay by default.
6. Use `focus_app` before keyboard-only operations when the target app is not foregrounded.
7. Use `wait` after launches, page changes, animations, or app transitions.
8. Use `open_start_menu` for the Windows Start/Search menu instead of guessing taskbar coordinates.

## Coordinate Guidance

- Coordinates are absolute virtual-screen pixels.
- For multi-monitor setups, the virtual screen may begin at a negative `x` or `y`.
- Prefer moving to the center of a target rather than its edge.
- Prefer `elementIndex` when available; it is more stable than visual coordinate guessing for classic HWND-backed controls.
- Use rectangular screenshots when the target area is known; they are faster and reduce visual clutter.
- Pass `includeCursor: false` only when you need a clean screenshot without the cursor marker.
- If a click misses, take another screenshot and recalibrate instead of repeating blindly.
