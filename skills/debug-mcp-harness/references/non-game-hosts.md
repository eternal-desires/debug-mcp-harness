# Applying the pattern outside game modding

Any host with a plugin, scripting or automation API can carry a debug bridge. Where it lives
and which tools pay off:

| Domain | Bridge lives in | High-value tools |
|---|---|---|
| **Game engines** (Unity, Unreal, Godot editors) | Editor plugin / tool script | Scene-tree query, enter/exit Play mode, read and set component values, run tests, capture viewport |
| **3D / CAD** (Blender, FreeCAD, Fusion 360, KiCad) | Python add-on / API | Scene or model graph, object transforms and properties, export, geometry checks (manifold, normals, clearance/DRC) |
| **Audio** (REAPER, Ableton, Bitwig) | ReaScript / Remote Scripts / Max for Live / controller API | List tracks, clips and FX, set parameters, offline render returning loudness, peak and RMS stats |
| **Image editing** (Photoshop UXP, GIMP, Krita) | Plugin scripts | Layer tree, run a filter with parameters, export one layer or region to inspect, read pixel stats |
| **Office** (Excel/Word add-ins, LibreOffice UNO) | Office.js add-in / UNO macro bridge | Read and write ranges, recalculate, list formula errors, document structure, trigger the add-in's commands |
| **IDEs** (VS Code, JetBrains) | Extension | Run commands, read diagnostics, drive the debugger (breakpoints, step, evaluate), read the extension's own state |
| **Electron / web apps** | Dev-only route, IPC or DevTools Protocol | Dump app/store state, dispatch actions, read console and network, feature flags |
| **Streaming / broadcast** (OBS) | obs-websocket (already a bridge) | Switch scenes, list sources and filters, stream/record status, dropped-frame stats |
| **Mobile apps** | Debug-build HTTP endpoint, `adb`, simctl | Navigation stack, feature flags, mock push, location and network conditions, view hierarchy |
| **Home automation / IoT** (Home Assistant, ESPHome) | Existing REST/WebSocket API or a custom component | Entity states, call services, inject sensor values, watch the event bus with `wait_for` |
| **Browser extensions** | Background/service worker exposing a dev message port | Extension storage, content-script state, trigger actions on a test page |
| **Apps without a plugin API** | OS accessibility (Windows UI Automation, macOS AX) | Control tree by automation ID, invoke/toggle/set value, single-window capture |

## Translating the tool catalogue

| Game tool | General equivalent |
|---|---|
| Camera / pose | Viewport, scroll position, selection, active document or tab |
| Inventory / items | Document model: layers, tracks, cells, objects, store state |
| In-process frame capture | Render the viewport or canvas to an image inside the app |
| Entity / world queries | Query the object model, DOM or scene graph by ID, type or tag |
| Time control / snapshots | Undo checkpoints, transport position, fake clocks, fixture reload, DB snapshot |
| Events / `wait_for` | App event bus, log tail, "wait until render, recalculation or job finished" |

The rule is the same everywhere: state and logic go through structured tools, and what the
user will *see* gets checked with a screenshot.
