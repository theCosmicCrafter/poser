# Adversarial Review and Repair Report — 2026-12-05

Scope: canonical schema/serialization, coordinate math, skeleton/FK/IK, GLB ingestion, deterministic CPU renderer, keypoint passes, ComfyUI V3 adapters, browser editor, file-system bridge, licensing/dependency boundaries, and denial-of-service behavior. Method: manual hostile-input review, static analysis with Bandit, dependency audits with pip-audit and npm audit, RFC conformance review, unit regression tests, and recorded browser adversarial regression passes.

## Repaired findings

| Area | Failure found | Repair |
|---|---|---|
| Browser editor | Bone names were interpolated through `innerHTML`, creating a markup-injection sink. | Replaced with DOM `option` nodes/textContent; regression test scans for the sink. |
| Browser supply chain | Three.js was loaded from a CDN, creating mutable third-party runtime risk. | Vendored pinned Three.js 0.160.0 modules and license/notice files. |
| WebGPU contract | WebGPU renderer initially absent, then missing dependencies and a default-export constructor mismatch. | Vendored dependency graph, corrected construction, and verified graceful WebGL2 fallback. Hardware WebGPU remains environment-dependent. |
| Canonical hashing | Python and JavaScript floating-point formatting could differ for semantically identical scenes. | Implemented ECMAScript-style shortest-round-trip numeric serialization and UTF-16 key ordering in Python; randomized float formatting comparison against Node.js had zero mismatches in 300 cases. |
| Browser/Python FK mismatch | Browser FK ignored actor root transforms. | Actor transform is now applied before display/IK; recorded JSON-edit regression confirms root translation affects the viewport. |
| Camera reproducibility | Orbit state was viewport-only and not serialized. | Camera transform now initializes from canonical state and commits position/quaternion on orbit end; recorded hash/transform verification passed. |
| ComfyUI integration | `WEB_DIRECTORY` was missing, so the frontend extension would not load; edited widget JSON was ignored when an upstream scene socket existed. | Added `WEB_DIRECTORY`, scene_json precedence, and localStorage-based editor/widget synchronization. |
| Asset traversal | Relative GLB paths could escape the repository/asset root and network schemes were reachable. | Rejects network schemes, absolute/parent traversal, and root escapes; verifies optional asset SHA-256. |
| Output/bridge traversal | Export and bridge endpoint paths could escape the ComfyUI working directory. | Added containment validation and atomic writes. |
| Bridge IPC | Request/response files were non-atomic and adapter exceptions could leave clients hanging. | Atomic file replacement and structured error responses. |
| License firewall | The Blender-side `bpy` script was present but not explicitly license-marked. | Marked GPL-3.0-only and added the GPL text in the isolated bridge directory; core remains MIT with zero `bpy` imports. |
| GLB loader | Unsupported transforms/textures/sparse accessors/multiple skins could be silently misread; triangle indices and skin weights were not validated. | Explicitly rejects unsupported or malformed data; validates finite geometry, index bounds, normalized weights, IBM count, opaque materials, and MVP skin topology. |
| Renderer contract | Background normals used encoded neutral gray instead of contract black; environment background was ignored; RGB lacked 2x2 supersampling; orthographic cameras and near-plane clipping were unsupported. | Implemented contract background semantics, environment color, 2x2 RGB supersampling, orthographic projection, and near-plane clipping with regression tests. |
| Renderer math | Nonuniform scale used the direct matrix for normals instead of inverse-transpose; attributes were screen-linear rather than perspective-correct. | Inverse-transpose normals and perspective-correct attribute interpolation. |
| Renderer robustness | Spot/area lights could be silently ignored; very large renders could exhaust memory. | Unsupported enabled light types now fail explicitly; `SA3D_MAX_RENDER_PIXELS` defaults to 4,194,304. Rasterization was vectorized, reducing the procedural 512x512 reference render to about 0.56 seconds on this VM. |
| Quaternion invariants | Equivalent negative-hemisphere quaternions could enter pose/IK output. | Semantic validation rejects noncanonical signs; IK and pose-library imports canonicalize signs. |
| Coordinate tests | Transform coverage was vector/quaternion-only. | Added rigid translation+rotation round trips and explicit actor-forward semantic checks. |
| Instance IDs | IDs had no uint32 upper bound despite uint32 mask storage. | Schema now constrains IDs to `1..4294967295`. |
| Keypoints | Selecting DWPose layout on an OpenPose-anchor rig zeroed even shared body indices. | Falls back to shared body indices 0-17 while leaving unavailable foot/face/hand ranges explicitly zero. |
| Pose ingestion | Missing canvas dimensions silently became 1x1 and invalid person indices clamped. | Missing dimensions or out-of-range people now fail explicitly. |
| Pose formats | MHR70/Kimodo inputs could be silently interpreted with OpenPose indices. | Unsupported formats now fail explicitly instead of guessing. |
| Bridge trust | Pulled/pushed scenes were not revalidated at the ComfyUI boundary. | Push/pull validate canonical scenes and refuse invalid content. |
| JSON resource use | Multiline node inputs had no size cap. | Scene and pose JSON input sizes are bounded by configurable environment variables. |
| Frontend visibility | Invisible actors/props still emitted empty mask channels. | Mask batch now includes visible entities only. |

## Verification evidence

- `pytest -q tests/test_core.py`: **25 passed**.
- `compileall` over `src`, `comfyui_nodes`, `bridges`, `tools`: passed.
- Bandit over project Python code: no findings.
- pip-audit after upgrading the local test environment installer: no known vulnerabilities in runtime dependencies; local `poser-core` is not published to PyPI and is reported as skipped by the auditor.
- npm audit for `three@0.160.0`: zero known vulnerabilities.
- Secret grep: no private keys, tokens, passwords, or API-key material found.
- Browser recorded regression: startup, fixture hash, FK hash, restored IK hash, export/Python hash parity, camera orbit serialization, and JSON editing all passed. No error-level console entries.
- Browser backend caveat: `navigator.gpu` exists but `requestAdapter()` returns null because the automation browser is launched with `--disable-gpu`/software ANGLE. The vendored WebGPU renderer loads and correctly enters its WebGL2 fallback; hardware WebGPU activation remains unproven in this sandbox.

## Residual risks explicitly accepted or requiring external validation

1. **ComfyUI host execution** is still unverified. V3 signatures were checked against live upstream source, but no ComfyUI server/torch host was installed in the sandbox.
2. **Real Blender execution** is unverified because launching Blender is prohibited in this environment. The adapter is contract-tested only through the mock IPC server.
3. **Unreal conversion semantics** are mathematically round-trip tested and match the frozen actor-forward checks, but no UE5 editor fixture has validated them.
4. **Monocular ingestion** remains a deliberately weak geometric MVP with caller-supplied depth; it is not a neural or metrically accurate pose lifter.
5. **CPU renderer** intentionally supports only the documented MVP glTF subset and lighting model. Unsupported features fail rather than being approximated.
6. **Canonical serialization** matches JavaScript for randomized finite float formatting and tested object fixtures; exotic Unicode string ordering is implemented as UTF-16 ordering but should be covered by additional cross-language fixtures before external interchange is treated as finalized.
