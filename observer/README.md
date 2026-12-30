# Multiwatch observer library for Windows x64

This is a proposed host interface for a tournament build of Deadlock. **A standard Steam installation has no host for this DLL.** The library calls a renderer supplied by an authorized client. This package contains no game renderer, game files, account access, executable patches or automatic loading mechanism.

## What to request from the tournament's Valve contact

> Can the tournament client expose one render request per observer camera against the same live simulation snapshot? We need the primary view and up to five additional panel targets, each with a player or independent free camera, matching HUD and one selectable listener. The server should grant the feature only for a named event and spectator seat and revoke it before a role change. We can supply the view selection code, a C interface, and a test host. Which client source branch or supported extension interface should implement the renderer?

A player selector, a list of positions, and an encoded video of the main view cannot provide another full game render. This proposal reuses the observer's session and world. It requires no additional player connections. Whether the client receives every player's HUD fields is a separate question for the host. Missing player data must stay missing.

## Build and check

From this directory in a Visual Studio x64 developer prompt or a Windows shell with the C++ build tools installed, run `build.bat`. The default output is `../build/observer`. An optional first argument selects a separate output directory. The script compiles the library and links the offline checker against it. Run `observer_check.exe` beside `multiwatch_observer.dll` to repeat the checks. The checker uses synthetic view identities. It produces no game pictures.

To build a review ZIP from the full repository, run `python observer/package.py`. The archive contains only this interface, its checker, code and build outputs. The existing Multiwatch UI lives in the repository under `ui/`. Neither the UI nor any modified game binaries are required to run the checker.

## Host contract

Use `observer.h` with `multiwatch_observer.lib` or compile `observer.c` directly into a reviewed host. These function names belong to this project. They are not Valve API names.

1. The host verifies event permissions and the spectator role, then captures a single immutable scene for the current frame. The host owns the authorization decision. Neither a UI flag nor this library grants access. Set a new nonzero seat generation for every grant, including reconnections. Clear old panels, cameras and queued work on revocation.
2. Run the existing Multiwatch UI in the host's observer HUD. The host publishes the current player, available player bitmask, seat state and portrait slot numbers as described at the top of `ui/multiwatch.js`. Evaluate `mwObserverLayout(hud)` from `panorama.js` after the UI update. A null result means the HUD is incomplete. Keep the primary view alone.
3. Populate `MWLayout` with the match and seat that **created this HUD**, and map the returned `visible`, `pane`, `sound`, and `show_hud` directly. Map each `slots[k]` to `panel[k]` in the order `wanted, free, part`. Preserve gaps. Player IDs are one-based controller slots, not portrait positions. The UI controls panel placement. A zero part means a floating window, or the full primary view for panel 0.
4. Call `mw_observer_render_v1` once for the frame. The host's draw callback receives the same snapshot and a different panel request on each call. For panel 0 it can use the existing primary image. For each additional panel it must draw the same world into a private target, with its own camera and associated HUD. Independent free cameras are keyed by panel. The host handles their movement, bookmarks and pose reporting. Preserve the active observer's visibility restrictions. Never change the primary target as a side effect of drawing an inset.
5. The callback reports the frame, seat, panel and actual camera and HUD player IDs from the staged result. A free camera has no bound player. When the HUD is off or unavailable, clear it. A failure in any panel invalidates the batch. The library checks identities and cannot inspect the image content.
6. On `MW_OK`, the host must verify the grant and snapshot are still current immediately before presenting all panels together and switching the audio listener. Otherwise discard the batch, clear earlier extra views and use the native presentation and sound. No pointers or frames are retained by the library.

## Acceptance checks

In the repository, `python -m pytest -q tests/test_offline.py -k observer_library` drives the real Multiwatch UI in the offline Panorama harness, sends the resulting layouts to the compiled DLL through the test host, and checks panel and player identity. It covers portrait selection, six views, menu suppression, switching the second extra camera to a different hero, moving the listener, free camera, a closed panel and revoking the seat.

Before production, the host developer must verify actual pixels and audio on an authorized tournament build. Check a single moving event in two views at the same tick, independent HUDs and free cameras, and clearing all secondary views on disconnect, role change and rejoin. Measure latency and frame rate on the target machine. These in-client checks have not been performed.
