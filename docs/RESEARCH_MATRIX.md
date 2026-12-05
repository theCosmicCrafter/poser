# GATE 1 — Clean-Room Research Matrix

**Status:** `[ACTIVE: GATE 1]` draft for review  
**Audit date:** 2026-12-05  
**Clean-room rule:** this document records architecture, licenses, formats, UX ergonomics, and failure modes only. No source code, proprietary rigging assets, or closed parsers are copied into this project.

## GATE 0 inputs frozen by the user

- **Topology:** canonical JSON/glTF scene-graph core with a lightweight ComfyUI viewport and optional DCC live bridge.
- **Viewport:** Three.js + WebGPU, with WebGL2 fallback.
- **First DCC bridge:** Blender, isolated out-of-process.
- **DCC version policy:** current Blender LTS and Unreal Engine 5.x.

## Verification method

Each GitHub source below was cloned or inspected at the listed commit on 2026-12-05. Licenses were read from the repository's license/documentation files, not inferred from memory. ComfyUI-native nodes were inspected in `comfyanonymous/ComfyUI` at `d88d77d` (2026-12-04). Blender Rigify and Unreal Engine entries use linked official documentation because those products are not small standalone repositories. Anything not directly verified is marked `[VERIFY]`.

## Executive summary

The strongest implementation pattern is **not** any single upstream project:

1. Use **castcut's rig-state shape** as the clean-room reference for canonical state: glTF Y-up metres, figures facing `+Z`, bone-local quaternion maps, explicit camera position/target/FOV, and deterministic projection back to OpenPose points.
2. Use **WAS Node Suite's explicit `Model3D` contract** as evidence that the scene core should declare units, handedness, image orientation, skeleton bind state, and camera matrices rather than leaving them implicit.
3. Use **VNCCS Pose Studio** as the main ComfyUI interaction benchmark: browser-side Three.js posing, continuous manipulation, pose tabs/libraries, multi-character state, Mixamo/OpenPose/SAM3D import paths, and browser capture synchronization. Use its **3D Factory conditioning pass design** as proof that depth/normal/object-id passes can be rendered in a browser viewport with camera metadata.
4. Use **ComfyUI's native 3D and SAM3D nodes** as compatibility targets for type names, camera-info payloads, pose-data formats, GLB/BVH export expectations, and V3 node schema style—without copying GPL implementation code.
5. Treat **Blender and Unreal as external DCC processes**. Blender add-ons and Rigify/MPFB2 are GPL-family; Unreal is proprietary. Both belong behind file/WebSocket/JSON contracts, never as in-process core dependencies.
6. Treat **PoseStudio** as UX/rigging research only. It is AGPL with additional terms and includes parsers for multiple formats; its exact implementation must remain outside the MIT/Apache core.

## Matrix legend

- **Viewport/backend:** where scene evaluation and rendering happen.
- **Rig/IK:** rig representation and solver style, when present.
- **Serialization:** scene/pose/camera persistence formats.
- **Conditioning:** outputs relevant to ComfyUI control passes.
- **License fit:** whether the source can be used as a direct dependency, a bridge reference, or UX-only research.

## Research matrix

| Source | License + verified revision | Viewport/backend | Rig/IK and coordinate behavior | Serialization | Conditioning passes | Architectural takeaways | Failure modes / clean-room risk |
|---|---|---|---|---|---|---|---|
| `PoseStudio/PoseStudio` | **AGPL-3.0-only + additional terms**; `9bc74a6`, 2026-12-03. `LICENSING.md` says AGPL v3, attribution/name/trademark terms, commercial dual-license; versions through 0.4.4 were GPL v3. | Qt6/C++ desktop, Vulkan viewport, optional Cycles render plugin, OpenXR VR. | Full-body IK in joint space with limits, planted feet, balance, stepping, self-collision; GPU dual-quaternion skinning; rig-role normalization into an internal rig standard. Imports FBX, glTF/GLB, VRM, USD/USDZ, OBJ and native figure files. | Versioned `.pss` project files; pose save/load; FBX/glTF/VRM/USD import. No ComfyUI-oriented JSON contract verified. | Final RGB renders and viewport data views such as normals/UV/AO; no ComfyUI conditioning-pass pipeline verified. | Best reference for high-end posing ergonomics, joint limits, rig-role normalization, full-body IK expectations, and project/pose separation. | **Do not copy code or parsers.** AGPL + additional terms are incompatible with the desired permissive core. Native `.duf/.dsf` support also raises clean-room sensitivity because the project must not copy proprietary Daz parsers or assets. Desktop/Vulkan/Cycles cannot be validation targets in Devin's VM. |
| `AHEKOT/ComfyUI_VNCCS_Utils` | **MIT**; `fffc6ed`, 2026-11-29. | ComfyUI browser widget using vendored Three.js `0.160.0`, WebGL renderer, OrbitControls/TransformControls. 3D Factory uses SparkJS/Three for Gaussian scenes. | Pose Studio manipulates a MakeHuman-derived morphable mannequin in browser. Defines FK/IK chains and an analytic two-bone IK solver. Animation keyframes store local quaternions and use shortest-path interpolation. Multi-character state supports up to four characters. | Hidden `pose_data` STRING JSON state; pose library JSON import/export; Mixamo FBX animation import; OpenPose/SAM3D image-to-pose import paths; persistent scene/camera state for 3D Factory. | Pose Studio outputs rendered pose `IMAGE` list plus `lighting_prompt`. 3D Factory conditioning renderer emits **depth**, **normal**, and **object_id** passes plus camera near/far, projection matrix, camera world matrix, and approximation metadata. | Most relevant ComfyUI UX benchmark: real-time in-node viewport, continuous manipulation, pose tabs, reusable libraries, tracing reference, lighting controls, multi-pose batches, capture-size limits, backend/frontend synchronization. 3D Factory is direct evidence for browser-rendered conditioning passes with explicit camera metadata. | Pose Studio output is primarily RGB/prompt oriented, not a complete depth/normals/OpenPose/mask conditioning bundle. Browser capture coupling can make headless replay difficult unless scene state is canonical and re-renderable. MakeHuman asset use is acceptable only if the exact CC0-pack provenance is preserved. |
| `WASasquatch/was-node-suite-comfyui` | **MIT**; `4de6fe0`, 2026-12-03. | Hybrid backend: Python/Torch mesh rasterization plus browser Three.js render jobs. Browser jobs draw PNG, depth, and normal passes and post them back to the node. | Canonical `Model3D`: metres, right-handed, Y-up, facing `+Z`; image `v` runs downward. Skeleton stores names, parents, model-space rest matrices, inverse-bind matrices, and VRM humanoid mappings. Animation rotation channels are quaternion `xyzw`. | GLB, glTF, VRM, FBX, OBJ inputs; internal typed `WAS_MODEL_3D`, `MESH`, file types, `WAS_CAMERA_VIEWS`; mesh/model metadata carried explicitly. | `WASMeshRenderViews` outputs colour images, depth, normals, masks, and structured camera views. Depth is white-near/black-far in documented normalized form; normals are camera-space `n * 0.5 + 0.5`, `+X` right, `+Y` up, `+Z` toward camera. | Best reference for explicit scene invariants and pass semantics. Shows the value of typed scene/camera payloads and deterministic CPU/GPU-independent rasterization tests. Also demonstrates VRM-oriented character assembly/rigging concepts. | Very broad suite with heavy Torch and custom-model assumptions; do not absorb its dependency surface. Browser render-job pattern requires an open browser/client and must not become the only execution path. FBX support/license details need separate dependency review before use. |
| `andreszs/ComfyUI-OpenPose-Studio` | **MIT**; `f61ac04`, 2026-11-18. | Native 2D canvas editor in ComfyUI web UI; Python/OpenCV renderer for output image. | No 3D rig or IK. Edits OpenPose body/face/hand keypoints directly in pixel space, including hand-focused editing and multi-pose transforms. | Standard and legacy OpenPose JSON import/export; pose files/collections; accepts `POSE_KEYPOINT` in DWPose array format. | Outputs `IMAGE`, `JSON`, and `POSE_KEYPOINT` (`KPS`). Inputs include `pose_json`, body/hand/face booleans, optional `pose_keypoint`, optional `CONDITIONING_AREAS`. | Best compatibility reference for ControlNet/OpenPose keypoint shapes, pose-library UX, partial poses, hand editing, and deterministic raster rendering. | Strictly 2D; cannot infer occluded depth or camera-consistent multi-view poses. Legacy malformed JSON compatibility can contaminate schema design if accepted uncritically. |
| `Work-Fisher/ComfyUI-Fisher-Pose` | **MIT**; `ab9d3b2`, 2026-10-10. Vendored VNCCS core is MIT; MakeHuman body pack CC0; three.js MIT. | ComfyUI browser editor using a vendored VNCCS/Three.js mannequin. | Supports 0–3 people, independent joint positions, body angle, position, torso-facing offset, shared camera. Python performs deterministic camera projection and prompt construction. VNCCS-derived editor supplies mannequin IK/interaction. | `scene_json` state with points, camera azimuth/elevation/distance/target/zoom, people, body angles, positions and prompt style. | Outputs prompt STRING, mannequin pose IMAGE, and camera preview IMAGE. Uses DWPose optionally for photo-to-pose recognition. | Useful multi-person composition and camera-language reference. Demonstrates validating finite scene values, separating editor camera from capture camera, and projecting 3D joints to OpenPose-like 2D references. | Strongly coupled to Qwen Image 2.1/AnyAngle workflows and prompt conventions. Not a general-purpose scene manifest or conditioning-pass system. Vendored upstream code must not be imported wholesale into this project. |
| `doodersrage/castcut` | **MIT**; `d445d543`, 2026-12-04. Bundled bodies are Blender Studio Human Base Meshes, **CC0**, rigged by the project and exported as GLB. | React/Three.js WebGL pose editor; shared math module can run without WebGL for tests and pose lifting. | glTF Y-up metres, figure faces `+Z`, figure left is `+X`. 19-bone skeleton. Rig state stores hips world position and each bone's local rotation as quaternion `[x,y,z,w]`. Math implements forward kinematics, two-bone IK with joint limits, head look-at, mirroring, depth flipping, pose lifting, and deterministic projection to 18 OpenPose points. | `PoseRig3d` JSON-like state: version, figures, bone quaternion map, proportions, camera position/target/FOV, optional camera-choice metadata and lifted-from provenance. Bodies are GLB; rest skeleton generated into a framework-independent module. | The editor projects the rig through its camera and writes the same 18-point pose representation consumed by the rest of the app. RGB rendering exists, but depth/normals/masks are not the feature focus. | **Best schema/ergonomics donor concept** for this project: canonical rig truth independent of renderer, quaternion-first serialization, camera as part of scene truth, reproducible projection, unit-testable math without WebGL, CC0 base-body provenance. | Application-specific and limited to 1–3 people/19 bones/two body meshes. Not a ComfyUI node. No full finger/face rig, no DCC bone-map coverage, no conditioning-pass stack. Use architecture, not code. |
| `alexisrolland/ComfyUI-Blender` | **GPL-3.0**; `1203383`, 2026-08-20. | Blender add-on (`bpy`) plus ComfyUI custom nodes. Connects to ComfyUI `/ws` WebSocket and HTTP endpoints. Current README says add-on v4.x supports Blender 5.0; v3.3.4 is the last for Blender 4.5. | Not a scene/rigging bridge. Focuses on workflow inputs/outputs, including 3D model input/output and GLB saving. | ComfyUI workflow JSON in API format; Blender panel auto-composed from Blender input/output nodes. Downloads generated files/3D outputs. | No scene-conditioning passes. Can move generated images/3D files between Blender and ComfyUI. | Good reference for bridge operational details: client IDs, WebSocket progress events, queue status, file download, workflow API format, Blender-version compatibility policy. | GPL and `bpy` must remain out of process. It is a workflow remote-control bridge, not a deterministic scene synchronization protocol. Uses Python `ast.literal_eval` on stored workflow/output strings—a pattern not to copy. |
| `AIGODLIKE/ComfyUI-BlenderAI-node` | **GPL-3.0**; `b6729c9`, 2025-11-19. | Blender add-on embedding/translating ComfyUI-style nodes inside Blender; connects to or launches ComfyUI. | Blender-native camera input, compositing data, bone posing, model import/replacement, Grease Pencil masks. | ComfyUI workflow/node-tree presets, images, models, compositing channels. | README demonstrates camera input, composite depth channel, ControlNet image composition, bone-driven character posing, live sampling preview. | Useful UX evidence that Blender cameras, bones, render layers, depth/compositing, and generated meshes can be first-class bridge objects. | GPL and Blender-version drift: README recommends Blender 3.5/3.6/4.0 while `bl_info` declares Blender 3.0 minimum; current Blender LTS support is `[VERIFY]`. Architecture embeds too much of ComfyUI inside Blender for this project's clean boundary. |
| ComfyUI native 3D/pose nodes (`comfyanonymous/ComfyUI`) | **GPL-3.0**; `d88d77d`, 2026-12-04. | Native V3 nodes and frontend 3D viewport/types. | `Load3D` supports `.gltf`, `.glb`, `.obj`, `.fbx`, `.stl`, `.spz`, `.splat`, `.ply`, `.ksplat`. `model_3d_info` placement is documented as position/rotation/scale in Y-up world space. SAM3D uses `MHR_POSE_DATA` and external Y-up rig `KIMODO_POSE_DATA`. | Typed file payloads (`File3D*`), `Load3DCamera`, `Load3DModelInfo`; `BuildPoseFile` creates animated GLB or BVH. BVH supports cm/m units. GLB styles include body mesh, bones-only, OpenPose, and SCAIL capsule rigs. | `Load3D` outputs image, mask, mesh path, normal, camera info, recording video, model file, model info. `SAM3DBody_Render` outputs image in mesh/silhouette/openpose_2d/openpose_3d/scail styles; mesh shader options include normals and depth. SDPose extractor emits OpenPose-frame `POSE_KEYPOINT` with body/foot/face/hands. | Compatibility target for ComfyUI V3 schema, native type names, camera-info conventions, pose-data extensibility, and GLB/BVH export expectations. `BuildPoseFile` proves pose data can become interchange artifacts rather than remaining UI state. | ComfyUI is GPL; use public APIs and interoperability concepts, not copied implementation. Native nodes are experimental and inference/model dependent. `Load3D` viewport captures must not require manual viewport clicks on re-queue in this suite. |
| MPFB2 (`makehumancommunity/mpfb2`) | Source **GPLv3**; bundled asset packs are CC0 or CC-BY according to license/extension documentation. Repository/license inspected via live license page on 2026-12-05. | Blender extension/add-on. | Parametric human generation: body/face shape, skin, hair, clothes, rig and weight painting. Automatic rigging choices include Rigify with IK/FK. Uses standard Blender meshes/armatures. | Blender-native meshes/armatures; MakeHuman asset/character formats; exports through Blender's normal glTF/FBX/etc. pipeline. | None directly. | Good source of CC0/CC-BY rigged human test assets when individual asset licenses are verified. Useful for body-parameter UX and bone/rig compatibility tests inside the Blender bridge. | GPL source cannot be imported into the core. Do not bundle the add-on or its GPL code. Only bundle test assets after checking each asset pack/license and preserving notices. Blender execution remains external. |
| Blender Rigify | **GPL**; official Blender 5.3 manual, checked 2026-12-05. | Blender bundled add-on. | Modular automatic rig generation from building-block components; creates FK/IK controls, snapping tools, UI, stretchy/bendy deformation controls. Rigify does not skin mesh to the rig by itself. Official docs state generated rigs no longer need Rigify and can be distributed/used without it. | Blender armature/metarig data. | None directly. | Important bridge target: generated control rigs are a strong Blender-side posing/retargeting endpoint, and generated rigs can survive outside Rigify as ordinary Blender armature data. | GPL add-on code stays inside Blender. Do not reimplement by copying Rigify code. Generated-rig license/output nuances should be rechecked before redistributing templates `[VERIFY]`. |
| Unreal Engine Control Rig + Remote Control API | **Proprietary / Unreal Engine EULA**; official Unreal Engine 5.9 docs checked 2026-12-05. | Out-of-process Unreal Editor. Remote Control runs HTTP/WebSocket server in the editor. | Control Rig supports rig authoring/automation; Python scripting can automate rig workflows. Unreal coordinate invariant for this project: left-handed, Z-up, centimetres. | Remote Control API uses JSON messages over WebSocket, default `ws://127.0.0.1:30020`, and REST-like HTTP routes. It can read/write properties and call functions exposed to Blueprint/Python. | No conditioning passes by itself. Could drive UE cameras/rigs and render passes in a future bridge. | Correct integration shape for UE: external editor process, explicit object/property paths, JSON WebSocket contract, mockable protocol tests. Keep UE as optional downstream target after Blender. | Cannot install or launch Unreal in Devin's VM. Remote Control is marked Beta in docs. Scene synchronization must be contract-tested with fixtures; no direct engine dependency or copied engine code. |

## Cross-source architectural conclusions

### 1. Canonical scene core

The canonical scene manifest should be renderer-independent and versioned. Minimum required content:

- schema version and units/handedness metadata;
- actors, props, hierarchy, visibility, and instance IDs;
- skeleton definitions with parent indices/names, rest transforms, inverse-bind matrices or externally referenced bind data, and humanoid bone roles;
- bone-local rotations as normalized quaternions, with explicit quaternion component order;
- root translations/scales and optional per-bone translation channels;
- camera position/target or transform matrix, lens/FOV, near/far, resolution, aspect, and projection type;
- lighting state sufficient for deterministic RGB preview;
- asset references by content hash or stable URI, plus license/provenance metadata;
- render-pass definitions and deterministic output naming.

**Evidence:** castcut proves quaternion-first state and renderer-independent pose math; WAS proves explicit units/handedness/pass semantics; VNCCS proves practical browser editing and capture synchronization; ComfyUI native proves the need for interoperable camera/model info.

### 2. Coordinate invariant

The core canonical space should be **right-handed, Y-up, metres**, matching glTF/VRM/Three.js. Conversion contracts must explicitly map:

- glTF/VRM/Three.js: right-handed, Y-up, metres;
- Blender: right-handed, Z-up, metres;
- Unreal Engine: left-handed, Z-up, centimetres.

WAS uses the same canonical orientation and additionally declares facing direction (`+Z`) and image `v` direction. castcut declares figure facing and left direction. The suite should copy those *documentation practices*, not their code: every schema field that depends on orientation must say so.

### 3. Rigging and IK scope

For GATE 3, avoid full-body PoseStudio-scale IK. The vertical slice should use:

- FK bone manipulation for every bone;
- analytic two-bone IK for arms/legs;
- root/hips translation;
- head look-at or gaze target;
- anatomical joint limits where cheap and well-defined;
- deterministic FK evaluation and projection tests independent of WebGL/WebGPU.

This matches the proven complexity level in castcut and VNCCS without copying either implementation. PoseStudio's full-body balance/stepping/self-collision behavior is a later UX aspiration, not an MVP requirement.

### 4. Conditioning-pass contract

The MVP should emit synchronized passes from the same serialized scene and camera:

- RGB preview;
- depth;
- camera-space and/or world-space normals, explicitly labelled;
- OpenPose/DWPose-compatible keypoints;
- instance masks/object IDs;
- camera/lighting metadata JSON.

VNCCS 3D Factory demonstrates depth/normal/object_id plus camera matrices in a WebGL capture. WAS demonstrates colour/depth/normals/mask plus structured camera views. ComfyUI SAM3D demonstrates user-facing render styles for mesh, silhouette, depth/normals, and OpenPose-like outputs. The suite must define bit depth, normalization, color space, alpha/background behavior, camera-space convention, and matrix layout rather than copying any one project's implicit choices.

### 5. ComfyUI integration shape

The ComfyUI node should be a thin host around the canonical core:

- hidden or widget-visible `scene_json` / file reference input;
- deterministic scene hash in `IS_CHANGED` or equivalent V3 behavior;
- no dependence on manual viewport interaction at execution time;
- frontend widget only mutates canonical scene state;
- backend re-renders or validates passes from serialized state;
- outputs use native ComfyUI types where possible (`IMAGE`, `MASK`, `STRING`, typed 3D/camera payloads if appropriate).

OpenPose Studio demonstrates simple output typing; VNCCS demonstrates rich widget state and frontend/backend sync; native `Load3D` demonstrates camera/model-info payloads. The key divergence from current upstream patterns is strict headless reproducibility.

### 6. Blender bridge shape

Because Blender integration uses GPL `bpy`, it must be an optional add-on or subprocess bridge communicating through:

- glTF/GLB or USD files for asset/scene interchange;
- JSON/WebSocket or JSON-RPC control messages for live sync;
- explicit schema version/capability negotiation;
- deterministic mock IPC fixtures in CI.

`ComfyUI-Blender` supplies useful operational evidence for WebSocket client IDs, progress events, workflow files, and Blender-version support policy, but it is not a scene-sync protocol. BlenderAI-node supplies UX evidence for cameras, depth/compositing, bones, and model import. Neither should be copied.

### 7. Test asset policy

Candidate clean assets:

- Blender Studio Human Base Meshes, CC0, as used by castcut;
- MakeHuman/MPFB2 CC0 asset packs only after per-pack verification;
- procedural or newly authored VRM/glTF rigs under CC0/MIT/Apache-2.0.

Every bundled asset needs a license file, upstream URL, version/commit or archive hash, and transformation notes. GPL add-ons may be used during external generation of test assets only if the output license is verified as permissive; otherwise generate assets with clean tooling.

## Known gaps requiring GATE 2 decisions

1. **Exact canonical bone map:** VRM Humanoid should be canonical or first-class; Mixamo and UE Mannequin need mapping tables. MPFB2/Rigify naming needs a bridge-specific mapping layer.
2. **Depth encoding:** choose linear metric float/16-bit/24-bit packed representation and document background value. Do not mix WAS's normalized image convention with VNCCS's packed 24-bit convention unknowingly.
3. **Normals space:** support camera-space first for ControlNet-style consumers; optionally world-space. Label `+X/+Y/+Z` orientation and color packing exactly.
4. **OpenPose projection semantics:** decide whether keypoints are pixel coordinates in image space, normalized coordinates, or both. OpenPose Studio and SDPose use pixel-space frame dictionaries.
5. **Instance mask encoding:** decide integer object IDs versus color-packed IDs and provide a manifest mapping IDs to actors/props.
6. **WebGPU fallback:** WebGPU is preferred, but headless test infrastructure and WebGL2 fallback behavior need a small proof in GATE 3. Browser capture alone is insufficient for backend reproducibility.
7. **Blender version pinning:** GATE 0 selected current Blender LTS and UE 5.x. GATE 2 should name exact minimum versions after checking release timelines and bridge APIs.
8. **License boundary for ComfyUI custom nodes:** ComfyUI itself is GPL-3.0. The suite can remain permissive only if it does not copy GPL implementation and is distributed as an independent plugin using public interfaces; legal interpretation should be documented conservatively.

## GATE 2 inputs recommended for locking

- Canonical space: glTF-style right-handed, Y-up, metres; figures face `+Z` unless asset metadata overrides.
- Canonical bone rotations: local normalized quaternions `[x, y, z, w]`; no Euler-only persisted state.
- Canonical camera: world transform plus intrinsics, resolution, near/far, projection type; no dependence on viewport orbit state alone.
- MVP rig scope: one CC0 rigged humanoid, FK everywhere, analytic two-bone IK limbs, hips translation, head look-at.
- MVP passes: RGB, depth, camera-space normals, OpenPose/DWPose keypoints, instance mask, metadata JSON.
- Blender bridge: out-of-process JSON/WebSocket control plus GLB/glTF file interchange, mocked in tests.
- Core dependencies: Python standard library + `numpy` + `pydantic` or `jsonschema`; no `bpy`, no GPL runtime imports, no Torch requirement for scene validation/math.

## Confidence and risks

**Confidence:** 0.82. High confidence in license identification, viewport/rigging architectures, serialization patterns, and conditioning-pass evidence because primary sources were inspected directly. Medium confidence in MPFB2 output-asset nuances, current Blender version constraints, and Unreal bridge details because those depend on external product documentation/version policy rather than small inspectable repositories.

**Primary open risks:**

- Browser-rendered passes may not be reproducible across GPUs/browser engines unless validation tolerances and/or a backend rasterizer are defined.
- Quaternion conventions differ in component order, parent-local versus world space, and matrix layout; the schema must make these explicit.
- VNCCS/castcut-style analytic IK is sufficient for a vertical slice but not for credible full-body weight, balance, stepping, self-collision, or complex contacts.
- Blender bridge scope can expand uncontrollably; keep it to capability negotiation, scene file sync, camera/light/actor transforms, and render-pass retrieval for the first milestone.
