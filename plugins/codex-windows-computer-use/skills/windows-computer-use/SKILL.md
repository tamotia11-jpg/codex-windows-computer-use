# Windows Computer Use

Use this skill when the user asks Codex to control visible Windows desktop apps, click through a GUI, inspect what is on screen, type into an app, test a local app visually, or perform work that has no reliable API.

## Operating Rules

- Prefer direct APIs, CLI tools, files, or app connectors when they are available and safer.
- Use the computer-use tools for visible UI work: screenshots, window inspection, cursor movement, clicking, dragging, scrolling, typing, and hotkeys.
- Before changing important user data in a GUI, pause if the action is destructive, irreversible, or ambiguous.
- Keep actions small and observable: inspect the screen, act, then inspect again.
- Do not ask the user to manually perform a UI step unless permissions, login, 2FA, or OS security prompts block automation.

## Tool Workflow

1. Call `get_screen_info` to understand monitor size, cursor position, and the active window.
2. Call `screenshot` before interacting with an unfamiliar UI.
3. Use `get_active_window` or `list_windows` when you need to confirm which app is foregrounded.
4. Use `move_cursor` with absolute coordinates, then `click`, `drag`, `scroll`, `type_text`, or `hotkey`.
5. Recheck with `screenshot` after state-changing actions; screenshots show a visible cursor overlay by default.
6. Use `wait` after launches, page changes, animations, or app transitions.
7. Use `open_start_menu` for the Windows Start/Search menu instead of guessing taskbar coordinates.

## Coordinate Guidance

- Coordinates are absolute virtual-screen pixels.
- For multi-monitor setups, the virtual screen may begin at a negative `x` or `y`.
- Prefer moving to the center of a target rather than its edge.
- Use rectangular screenshots when the target area is known; they are faster and reduce visual clutter.
- Pass `includeCursor: false` only when you need a clean screenshot without the cursor marker.
- If a click misses, take another screenshot and recalibrate instead of repeating blindly.
