# Bridge patterns by engine / host

Every bridge has the same three parts: **listener thread** (localhost socket, NDJSON) ->
**queue** -> **drained on the main/game thread** each tick, then reply. Only the hook points
differ. [../templates/reference_bridge.py](../templates/reference_bridge.py) is a runnable model.
Gate every bridge behind a debug flag and keep it out of release builds.

## Minecraft (NeoForge / Fabric, Java)

- **Gate:** `-Ddebugbridge.port=47800` system property or a dev-only config. In Gradle run
  configs add `jvmArgs '-Ddebugbridge.port=47800'`. Do not start it when the property is absent.
- **Listener:** a daemon `Thread` with a `ServerSocket(port, 50, InetAddress.getLoopbackAddress())`.
  Parse lines with Gson (bundled).
- **Main thread:** a `ConcurrentLinkedQueue<Runnable>` drained in a tick handler:
  - Server/world logic: `ServerTickEvent.Post` (NeoForge) / `ServerTickEvents.END_SERVER_TICK`
    (Fabric), or `server.execute(runnable)`.
  - Client logic (camera, screens, rendering): `ClientTickEvent.Post` /
    `ClientTickEvents.END_CLIENT_TICK`, or `Minecraft.getInstance().execute(runnable)`.
  - Pick the side deliberately: the integrated server and client are different threads with
    different `Level` objects.
- **Useful hooks:** pose via `player.setYRot/setXRot` (+ `yRotO/xRotO`, `yHeadRot` to stop
  interpolation snapping back), `teleportTo`; inventory via `player.getInventory()`;
  `/tick freeze|step|rate` exists in vanilla since 1.20.3, so wrap it for time control;
  `server.getCommands().performPrefixedCommand(source, cmd)` for console passthrough;
  entity queries via `level.getEntities(null, AABB)`; raycast via `player.pick(dist, 0, false)`.
- **Frame capture:** on the render thread,
  `Screenshot.takeScreenshot(Minecraft.getInstance().getMainRenderTarget())` returns a
  `NativeImage`; downscale and `writeToFile`. Works while the window is unfocused; when
  minimized the framebuffer may be 0x0 or stale, so set `pauseOnLostFocus:false` in options.
- **Game tests:** for pass/fail logic prefer the GameTest framework; the bridge is for
  exploratory and visual verification on a running client.

## Unity (BepInEx / MelonLoader / editor, C#)

- **Listener:** `TcpListener(IPAddress.Loopback, port)` on a background `Thread`.
- **Main thread:** `ConcurrentQueue<Action>` drained in a `MonoBehaviour.Update()` on a
  `DontDestroyOnLoad` object. For time control, `Time.timeScale` and `Time.captureDeltaTime`.
- **Frame capture:** at `WaitForEndOfFrame`, `ScreenCapture.CaptureScreenshotAsTexture()` or
  render the camera into a `RenderTexture` and `ReadPixels`; `EncodeToPNG`.
- **Run in background:** `Application.runInBackground = true`, or the game stops updating
  when unfocused.

## Unreal (SML for Satisfactory, UE plugins, C++)

- **Listener:** `FRunnable` + `FSocket` (or `FTcpListener`) bound to `127.0.0.1`.
- **Main thread:** `AsyncTask(ENamedThreads::GameThread, [..]{ ... })`, or drain a `TQueue` in
  a `FTickableGameObject::Tick`. For SML, register a subsystem and drain there.
- **Console passthrough:** `GEngine->Exec(World, *Cmd)`; time control with `slomo`/`pause`.
- **Frame capture:** `FScreenshotRequest` / `UGameViewportClient::OnScreenshotCaptured`, or a
  `USceneCaptureComponent2D` into a render target, then `FImageUtils`. Set
  `t.IdleWhenNotForeground 0` so it keeps rendering in the background.
- **Headless:** dedicated server builds plus the bridge make tests that need no window at all.

## Godot (GDScript / C#)

- **Listener:** `TCPServer.listen(port, "127.0.0.1")` polled in `_process()`. That already
  runs on the main thread, so no queue is needed.
- **Frame capture:** `get_viewport().get_texture().get_image()` then `save_png`.
- **Time:** `Engine.time_scale`, `get_tree().paused`.

## Python-scriptable hosts (Blender, FreeCAD, GIMP, KiCad, REAPER)

- Run the socket on a thread and drain on the host's main loop: Blender `bpy.app.timers.register`,
  FreeCAD/Qt `QTimer`, REAPER `reaper.defer`. Never call the host API from the socket thread.
- If the host already has an MCP server (Blender does), use it and extend only what is missing.

## Electron / web apps

- Prefer the Chrome DevTools Protocol (`--remote-debugging-port`) or a dev-only IPC/HTTP route
  that exposes store state and actions. The browser tools already cover DOM reading.

## Native apps with no plugin API

- Windows UI Automation (`pywinauto`/`uiautomation`), macOS Accessibility. Address controls
  by automation ID, not coordinates. `PrintWindow` with `PW_RENDERFULLCONTENT` captures a
  single window without it being in front (it fails for some exclusive-fullscreen / DirectX
  surfaces, which is when in-process capture is worth building).
