# RFC 0001 — Canonical 3D Scene Architecture and Contracts

**Status:** `[ACTIVE: GATE 2]` draft for review
**Date:** 2026-12-05
**Supersedes:** none
**Related contract:** `schemas/scene.schema.json`
**Validation fixture:** `schemas/examples/minimal_scene.json`

## 1. Purpose

This RFC freezes the architecture and machine-readable contracts for a local-first ComfyUI V3 3D staging, rigging, and scene-assembly suite. It is the GATE 2 contract document. Production implementation begins only after the user replies `LOCK GATE 2`.

The architecture is a **canonical JSON/glTF scene-graph core** with:

- a lightweight Three.js editor viewport inside ComfyUI;
- deterministic rendering of synchronized conditioning passes;
- optional out-of-process Blender and Unreal Engine bridges;
- quaternion-only persisted bone rotations;
- explicit coordinate-system, unit, camera, pass, and asset-license metadata.

The existing single-file `index.html` prototype is useful UX evidence but is **not** the canonical architecture. Its Euler-like pose state must not be carried into the new scene manifest.

## 2. Scope lock

### In scope

- One or more CC0/MIT/Apache-licensed rigged humanoid actors and props.
- FK posing for every exposed bone.
- Analytic two-bone IK for arms and legs in the vertical slice.
- Root/hips translation, head look-at, camera orbit/look-at controls, and deterministic scene serialization.
- RGB preview, depth, camera-space/world-space normals, OpenPose/DWPose keypoints, instance masks, and camera/lighting metadata.
- GLB/glTF interchange and JSON scene manifests.
- Blender 5.2 LTS first bridge target behind an out-of-process JSON/WebSocket/file contract.
- Unreal Engine 5.x as a later downstream bridge target.

### Out of scope

- Diffusion model training or inference.
- Text/image-to-3D mesh generation.
- Full DCC sculpting, UV editing, retopology, or material authoring.
- Proprietary Poser/Daz/Cascadeur assets, parsers, or copied implementation code.
- In-process `bpy`, GPL libraries, Unreal Engine modules, CUDA, or PyTorch in the permissive core.
- PoseStudio-grade full-body balance, stepping, self-collision, and contact solving in the MVP.

## 3. Architecture overview

```text
┌────────────────────────────────────────────────────────────────────┐
│ ComfyUI web frontend                                               │
│                                                                    │
│  SA3D scene editor widget                                          │
│  Three.js WebGPU -> WebGL2 fallback                                │
│  manipulates only canonical scene JSON                             │
└───────────────┬────────────────────────────────────────────────────┘
                │ canonical scene JSON / scene hash
┌───────────────▼────────────────────────────────────────────────────┐
│ ComfyUI Python custom-node package                                 │
│                                                                    │
│  thin node adapters                                                │
│  schema validation + semantic validation                           │
│  deterministic scene evaluator / pass orchestration                │
│  no bpy, no GPL runtime imports, no Torch requirement              │
└───────────────┬────────────────────────────────────────────────────┘
                │ validated canonical scene
┌───────────────▼────────────────────────────────────────────────────┐
│ Renderer implementations                                           │
│                                                                    │
│  1. Python/NumPy CPU reference rasterizer: execution renderer      │
│     of record for deterministic ComfyUI passes                     │
│  2. browser Three.js renderer: interactive preview and optional    │
│     high-fidelity capture, never required for re-queue             │
│  3. optional DCC-rendered passes returned through bridge contracts │
└───────────────┬────────────────────────────────────────────────────┘
                │ files + JSON-RPC/WebSocket messages
┌───────────────▼────────────────────────────────────────────────────┐
│ Optional external DCC processes                                    │
│                                                                    │
│  Blender 5.2 LTS add-on/subprocess bridge first                    │
│  Unreal Engine 5.x Remote Control bridge later                     │
└────────────────────────────────────────────────────────────────────┘
```

The canonical scene manifest is the single source of truth. Viewport camera state, pose state, object placement, lighting, and render-pass definitions must all be represented in that manifest. Manual clicks in a viewport are authoring gestures only; they are never required to reproduce execution.

The **execution renderer of record** for ComfyUI passes is a deterministic Python/NumPy CPU rasterizer. The browser viewport is the authoring renderer and interactive preview, not a required execution dependency. A headless browser or DCC renderer may be used as an optional conformance renderer, but the CPU reference implementation defines the test baseline for the MVP. This is the chosen MVP path for satisfying headless re-queue reproducibility without requiring Torch, CUDA, PyOpenGL, a GUI browser, Blender, or Unreal in the ComfyUI server process.

## 4. Canonical scene invariant

Canonical scene space is fixed as:

| Property | Frozen value |
|---|---|
| handedness | right-handed |
| up axis | `+Y` |
| actor forward axis | `+Z` |
| linear unit | metre |
| rotation representation | normalized quaternion |
| quaternion order | `[x, y, z, w]` |
| matrix serialization | column-major 4x4, matching glTF/Three.js |
| camera view direction | camera-local `-Z`, matching glTF/Three.js cameras |
| image origin | top-left for emitted raster passes and 2D keypoints |

The scene schema fixes these values with `const` fields. They are repeated in every manifest so downstream conversion code cannot silently assume a different convention.

Actor-forward `+Z` is a semantic actor convention, not a camera-view convention. Cameras still look along local `-Z`, as glTF and Three.js cameras do.

### 4.1 Transform composition

Transforms use column vectors and homogeneous 4x4 matrices. A local transform is composed as:

```text
M_local = T * R * S
```

so scale is applied first, rotation second, and translation last. Parent-child composition is:

```text
M_world = M_parent_world * M_local
```

This is the same logical hierarchy order used by glTF and Three.js. Quaternion multiplication must be defined by converting through rotation matrices or by using Hamilton-product ordering equivalent to `R_world = R_parent * R_local`; implementations must not infer multiplication order from library naming alone. Direction vectors use the upper-left 3x3 matrix without translation. Normals use the inverse-transpose of the upper-left matrix and are renormalized.

## 5. Scene manifest contract

The machine-readable contract is `schemas/scene.schema.json`, JSON Schema draft 2020-12. Version `1` is the GATE 2 freeze candidate.

### 5.1 Top-level required fields

Every scene requires:

- `version`;
- `id`;
- `coordinate_system`;
- `entities.actors` and `entities.props` arrays;
- at least one camera in `cameras`;
- `lights` array, possibly empty;
- at least one render-pass definition in `render_passes`;
- `provenance.generator`.

Optional top-level sections cover assets, embedded skeletons, bone mappings, environment, and active camera selection.

### 5.2 Assets and provenance

Assets are references, not embedded binary payloads. Each asset has:

- stable `id`;
- `uri` or repository-relative/content-addressed path;
- asset `kind` (`gltf`, `glb`, `vrm`, `usd`, `usda`, `usdz`, `image`, `pose-library`, `other`);
- optional SHA-256;
- optional structured license and upstream source metadata.

Bundled test meshes must be CC0, MIT, or Apache-2.0. Restricted or unknown assets may be referenced only as external user-provided inputs; they must not be redistributed with the core package.

### 5.3 Entities

Actors require:

- unique string `id`;
- nonzero integer `instance_id`;
- `asset_ref`;
- `skeleton_ref`;
- world `transform`;
- `pose.bones` map;
- `visible` boolean.

Props require the same identity, asset, transform, and visibility fields but no skeleton or pose.

`instance_id` values are stable semantic IDs used by instance masks, object-ID passes, metadata, selection, and bridge synchronization. They are not array indices.

### 5.4 Skeletons and poses

A skeleton stores bone names, parent names, rest transforms, optional inverse-bind matrices, and optional canonical VRM humanoid roles.

Pose state is stored in `actor.pose.bones` as a map from bone name to bone-local channels:

- `rotation` is required when a bone entry exists;
- `translation` is optional and reserved for root motion, bone-length-preserving offsets, or rigs that explicitly expose translation;
- `scale` is optional and should normally be omitted for rigid humanoid posing.

Missing bones use the skeleton bind/rest transform. Persisting Euler-only pose state is invalid.

A skeleton may also declare `keypoint_sets`: layout-specific spatial anchors used for OpenPose/DWPose-style projection. Each keypoint anchor stores a semantic name, zero-based layout index, anchor bone, and bone-local offset in canonical metres. Missing entries in a layout are emitted with zero confidence rather than invented. This is necessary because nose, eye, ear, face, and hand landmarks cannot generally be derived from bone centers alone.

### 5.5 Cameras

Camera canonical state is a world `transform` plus projection intrinsics. `look_at` may be stored as an authoring hint, but renderers must use `transform`; otherwise duplicated camera state can diverge.

Perspective cameras require:

- vertical FOV in degrees;
- positive near and far clipping distances.

Orthographic cameras require:

- orthographic height in metres;
- near and far clipping distances.

Semantic validation requires `far > near` after conversion to canonical units.

### 5.6 Lights and environment

Lights have type, transform, linear RGB color, intensity, enable state, and optional shadow/spot/area parameters. Directional and spot light direction is the light's local `-Z` axis transformed into world space; point/spot/area position is the transform translation. Area lights additionally use local `+X`/`+Y` for width/height axes when supported. The environment stores background color, ambient color/intensity, and optional HDRI asset reference.

Exact light-unit conversion is renderer-dependent; therefore deterministic tests must use fixed renderer configuration and compare against fixed reference outputs. Bridge metadata must preserve the canonical values without silently applying renderer-specific exposure.

### 5.7 Render passes

Render-pass definitions declare:

- pass type;
- camera reference;
- enable state;
- resolution;
- output container format, bit depth, color space, and compression;
- pass-specific parameters.

Version 1 recognizes:

- `rgb_preview`;
- `depth`;
- `normals_camera`;
- `normals_world`;
- `openpose_keypoints`;
- `dwpose_keypoints`;
- `instance_mask`;
- `camera_metadata`;
- `lighting_metadata`.

Unknown renderer parameters may be preserved in `parameters` but must not affect deterministic output unless a versioned renderer contract defines them.

### 5.8 Versioning and migration policy

`version` is an integer major contract version. Version 1 consumers must reject unknown versions rather than guessing. A future version 2 schema may add fields or migration behavior only through a new RFC; version 1 files remain valid version 1 files. Migration tools must write a new manifest and must not mutate a version 1 file in place. Renderer parameters do not redefine the scene schema version.

## 6. Coordinate conversion contract

### 6.1 Definitions

Let canonical coordinates be `C`, Blender coordinates be `B`, and Unreal coordinates be `U`.

- Canonical `C`: right-handed, Y-up, metres.
- Blender `B`: right-handed, Z-up, metres.
- Unreal `U`: left-handed, Z-up, centimetres.

Matrices below are written row-major for presentation. Matrix arrays serialized in scene JSON remain column-major.

### 6.2 Canonical to Blender

Positions and direction vectors, without unit scaling:

\[
M_{B\leftarrow C} =
\begin{bmatrix}
1 & 0 & 0 \\
0 & 0 & -1 \\
0 & 1 & 0
\end{bmatrix}
\]

\[
v_B = M_{B\leftarrow C}v_C
\]

Component form:

```text
b_x =  c_x
b_y = -c_z
b_z =  c_y
```

Inverse:

```text
c_x = b_x
c_y = b_z
c_z = -b_y
```

This maps Blender `+Z` up to canonical `+Y` up, and canonical actor-forward `+Z` to Blender `-Y`, matching Blender's conventional front-view orientation.

### 6.3 Canonical to Unreal

Unreal uses centimetres and a left-handed basis. The frozen semantic mapping is:

- canonical actor-forward `+Z` maps to Unreal forward `+X`;
- canonical `+Y` up maps to Unreal `+Z` up;
- canonical `-X` right maps to Unreal `+Y` right.

The conversion includes a handedness reflection, not merely a rotation:

\[
M_{U\leftarrow C} = 100
\begin{bmatrix}
0 & 0 & 1 \\
-1 & 0 & 0 \\
0 & 1 & 0
\end{bmatrix}
\]

Component form:

```text
u_x =  100 c_z
u_y = -100 c_x
u_z =  100 c_y
```

Inverse:

```text
c_x = -u_y / 100
c_y =  u_z / 100
c_z =  u_x / 100
```

### 6.4 Rotation conversion

Persisted rotations must be converted through rotation matrices, not by independently permuting quaternion components. For a rotation matrix `R_src` and orientation-only basis-change matrix `A_dst←src`:

\[
R_{dst} = A_{dst\leftarrow src} R_{src} A_{dst\leftarrow src}^{T}
\]

Then convert `R_dst` back to a normalized quaternion in `[x, y, z, w]` order. The scale factor `100` used for Unreal positions is excluded from the orientation matrix.

`q` and `-q` encode the same rotation. For deterministic hashing and comparison, quaternion sign is canonicalized into a consistent hemisphere:

1. if `w < 0`, negate all components;
2. if `w == 0`, use the first nonzero component in `x`, `y`, `z` order and negate when that component is negative;
3. normalize after conversion and round-trip operations.

### 6.5 Scale conversion

Uniform positive scale is invariant under these axis conversions. Nonuniform scale must be transformed as a full local matrix. Version 1 node UX should expose uniform scale for actors and simple positive axis-aligned scale for props. Arbitrary nonuniform skeletal scale is out of MVP scope.

### 6.6 Required numeric tests

GATE 3 implementation must include round-trip tests for positions, direction vectors, rotation matrices, and quaternions:

- `C -> B -> C` within `1e-5`;
- `C -> U -> C` within `1e-5`;
- representative rotations around all three axes and a non-axis-aligned quaternion;
- a transform containing translation plus rotation;
- actor-forward semantic checks: canonical `+Z` forward becomes Blender `-Y` and Unreal `+X`.

Tests must compare quaternions up to sign or canonicalize signs before comparison.

## 7. Bone mapping contract

Canonical humanoid roles use VRM 1.0 names. VRM 1.0 requires `hips`, `spine`, `head`, upper/lower arms and hands, and upper/lower legs and feet; chest, upperChest, neck, shoulders, eyes, jaw, toes, and fingers may be optional depending on the rig. The initial cross-skeleton table below is the version-1 retargeting contract. `schemas/bone_map.v1.json` is the normative machine-readable form of the same table; any future revision must update both artifacts together.

Mixamo exports are inconsistent about the namespace separator: both `mixamorig:Hips` and `mixamorigHips`-style names occur in the wild. Importers must normalize the prefix but preserve the original bone names in metadata. Unreal rows target the common UE5 Manny/Quinn skeleton; UE5 twist bones, `root`, `neck_02`, intermediate spine bones, IK helper bones, and finger metacarpals are auxiliary and are not canonical VRM roles.

### 7.1 Core body mapping

| VRM 1.0 role | Mixamo normalized name | UE5 mannequin name | Notes |
|---|---|---|---|
| `hips` | `mixamorig:Hips` | `pelvis` | Root motion usually lives here; UE `root` remains auxiliary. |
| `spine` | `mixamorig:Spine` | `spine_01` | Lower spine. |
| `chest` | `mixamorig:Spine1` | `spine_03` | Middle chest approximation; distribute rotation across intermediate UE spine bones when retargeting. |
| `upperChest` | `mixamorig:Spine2` | `spine_05` | Top chest/clavicle parent approximation. |
| `neck` | `mixamorig:Neck` | `neck_01` | UE `neck_02` is auxiliary. |
| `head` | `mixamorig:Head` | `head` | Required head role. |
| `leftEye` | — | — | Optional; not part of standard Mixamo/UE body skeletons. |
| `rightEye` | — | — | Optional. |
| `jaw` | — | — | Optional. |
| `leftShoulder` | `mixamorig:LeftShoulder` | `clavicle_l` | Optional clavicle/shoulder role. |
| `leftUpperArm` | `mixamorig:LeftArm` | `upperarm_l` | Required arm role. |
| `leftLowerArm` | `mixamorig:LeftForeArm` | `lowerarm_l` | Required arm role. |
| `leftHand` | `mixamorig:LeftHand` | `hand_l` | Required arm role. |
| `rightShoulder` | `mixamorig:RightShoulder` | `clavicle_r` | Optional. |
| `rightUpperArm` | `mixamorig:RightArm` | `upperarm_r` | Required. |
| `rightLowerArm` | `mixamorig:RightForeArm` | `lowerarm_r` | Required. |
| `rightHand` | `mixamorig:RightHand` | `hand_r` | Required. |
| `leftUpperLeg` | `mixamorig:LeftUpLeg` | `thigh_l` | Required leg role. |
| `leftLowerLeg` | `mixamorig:LeftLeg` | `calf_l` | Required leg role. |
| `leftFoot` | `mixamorig:LeftFoot` | `foot_l` | Required leg role. |
| `leftToes` | `mixamorig:LeftToeBase` | `ball_l` | Optional toe role. |
| `rightUpperLeg` | `mixamorig:RightUpLeg` | `thigh_r` | Required. |
| `rightLowerLeg` | `mixamorig:RightLeg` | `calf_r` | Required. |
| `rightFoot` | `mixamorig:RightFoot` | `foot_r` | Required. |
| `rightToes` | `mixamorig:RightToeBase` | `ball_r` | Optional. |

### 7.2 Finger mapping

VRM 1.0 thumb roles begin at the metacarpal. UE5 has no separate thumb metacarpal role in the common retargeting chain; `thumb_01_*` is therefore mapped to VRM `*ThumbMetacarpal`. UE5 finger metacarpals for non-thumb fingers are auxiliary twist/structure bones and remain unmapped.

| VRM 1.0 role | Mixamo normalized name | UE5 mannequin name |
|---|---|---|
| `leftThumbMetacarpal` | `mixamorig:LeftHandThumb1` | `thumb_01_l` |
| `leftThumbProximal` | `mixamorig:LeftHandThumb2` | `thumb_02_l` |
| `leftThumbDistal` | `mixamorig:LeftHandThumb3` | `thumb_03_l` |
| `leftIndexProximal` | `mixamorig:LeftHandIndex1` | `index_01_l` |
| `leftIndexIntermediate` | `mixamorig:LeftHandIndex2` | `index_02_l` |
| `leftIndexDistal` | `mixamorig:LeftHandIndex3` | `index_03_l` |
| `leftMiddleProximal` | `mixamorig:LeftHandMiddle1` | `middle_01_l` |
| `leftMiddleIntermediate` | `mixamorig:LeftHandMiddle2` | `middle_02_l` |
| `leftMiddleDistal` | `mixamorig:LeftHandMiddle3` | `middle_03_l` |
| `leftRingProximal` | `mixamorig:LeftHandRing1` | `ring_01_l` |
| `leftRingIntermediate` | `mixamorig:LeftHandRing2` | `ring_02_l` |
| `leftRingDistal` | `mixamorig:LeftHandRing3` | `ring_03_l` |
| `leftLittleProximal` | `mixamorig:LeftHandPinky1` | `pinky_01_l` |
| `leftLittleIntermediate` | `mixamorig:LeftHandPinky2` | `pinky_02_l` |
| `leftLittleDistal` | `mixamorig:LeftHandPinky3` | `pinky_03_l` |
| `rightThumbMetacarpal` | `mixamorig:RightHandThumb1` | `thumb_01_r` |
| `rightThumbProximal` | `mixamorig:RightHandThumb2` | `thumb_02_r` |
| `rightThumbDistal` | `mixamorig:RightHandThumb3` | `thumb_03_r` |
| `rightIndexProximal` | `mixamorig:RightHandIndex1` | `index_01_r` |
| `rightIndexIntermediate` | `mixamorig:RightHandIndex2` | `index_02_r` |
| `rightIndexDistal` | `mixamorig:RightHandIndex3` | `index_03_r` |
| `rightMiddleProximal` | `mixamorig:RightHandMiddle1` | `middle_01_r` |
| `rightMiddleIntermediate` | `mixamorig:RightHandMiddle2` | `middle_02_r` |
| `rightMiddleDistal` | `mixamorig:RightHandMiddle3` | `middle_03_r` |
| `rightRingProximal` | `mixamorig:RightHandRing1` | `ring_01_r` |
| `rightRingIntermediate` | `mixamorig:RightHandRing2` | `ring_02_r` |
| `rightRingDistal` | `mixamorig:RightHandRing3` | `ring_03_r` |
| `rightLittleProximal` | `mixamorig:RightHandPinky1` | `pinky_01_r` |
| `rightLittleIntermediate` | `mixamorig:RightHandPinky2` | `pinky_02_r` |
| `rightLittleDistal` | `mixamorig:RightHandPinky3` | `pinky_03_r` |

Retargeting implementations must handle missing optional bones by distributing rotation to the nearest mapped ancestor or by leaving the auxiliary bone at rest. They must not invent skin weights or proprietary rig correction data.

### 7.3 Bone-orientation retargeting rule

The mapping tables define corresponding humanoid roles, not identical bone-local axes. Coordinate conversion alone is insufficient for retargeting because source and target rest orientations differ. Version 1 uses world-space rest-relative rotation deltas:

```text
D_src_world = R_src_pose_world * inverse(R_src_rest_world)
D_dst_world = coordinate_convert_rotation(D_src_world)
R_dst_pose_world = D_dst_world * R_dst_rest_world
R_dst_pose_local = inverse(R_dst_parent_pose_world) * R_dst_pose_world
```

The resulting target-local matrix is converted to a normalized `[x, y, z, w]` quaternion. When a target parent is also being retargeted, evaluation proceeds recursively from root to leaves. Retargeting tests must compare world-space joint positions and end-effector directions, not raw bone-local quaternion equality.

### 7.4 MVP two-bone IK contract

The vertical slice uses position-only analytic two-bone IK for four chains inferred from canonical VRM roles:

- left arm: `leftUpperArm` → `leftLowerArm` → `leftHand`;
- right arm: `rightUpperArm` → `rightLowerArm` → `rightHand`;
- left leg: `leftUpperLeg` → `leftLowerLeg` → `leftFoot`;
- right leg: `rightUpperLeg` → `rightLowerLeg` → `rightFoot`.

Frozen behavior:

- inputs are chain identifier, world-space target, optional world-space pole target, and optional twist angle in radians;
- bone lengths come from rest skeleton geometry and remain fixed;
- unreachable targets are clamped deterministically to the reachable annulus rather than stretching bones;
- fully stretched or fully folded numerical singularities use deterministic epsilon clamps;
- the pole target selects the bend plane when it is non-degenerate;
- if the pole is degenerate, the solver uses the chain's previous bend direction projected into the valid plane; if that is also degenerate, it uses a deterministic chain-specific fallback axis;
- only the root and middle bone rotations are modified; the end bone's persisted local rotation is left unchanged;
- solver rotations use shortest-arc alignment plus the explicit twist channel rather than invented corrective/roll behavior;
- outputs are bone-local quaternion pose entries for the root and middle bones.

Anatomical joint-limit presets are not part of the MVP contract. They may be added as explicit skeleton metadata in a later schema revision; the MVP only enforces numerical reachability and stable singular behavior.

## 8. ComfyUI V3 node contract

These are **new proposed node IDs** for this suite. They are not claims about existing upstream node names. Internal node IDs use the `SA3D` prefix to reduce collision risk. The Python implementation will use the ComfyUI V3 node schema; exact widget construction may change only where ComfyUI V3 requires a different spelling, not where it changes logical I/O.

Custom type:

- `SA3D_SCENE` — immutable scene model or reference-counted scene object. It carries the canonical manifest, semantic validation report, validity flag, asset resolution state, and deterministic scene hash. Render/export nodes must reject scenes whose validity flag is false.

### 8.1 `SA3DSceneLoad`

Loads and validates canonical scene JSON.

| Socket/key | Type | Required | Behavior |
|---|---:|---:|---|
| `scene_json` | `STRING` multiline | yes | Canonical scene JSON text. |
| `strict` | `BOOLEAN` | yes, default `true` | Fail execution on validation errors when true; emit invalid scene plus report when false. |
| `scene` | `SA3D_SCENE` | output | Scene object with validity flag. |
| `validation_report` | `STRING` | output | Human/machine-readable JSON validation report. |
| `scene_hash` | `STRING` | output | SHA-256 hash of canonicalized scene content. |

Execution must be deterministic. The node performs no rendering and no network access.

### 8.2 `SA3DSceneEditor`

Interactive browser scene editor and authoritative state producer.

| Socket/key | Type | Required | Behavior |
|---|---:|---:|---|
| `scene` | `SA3D_SCENE` | optional input | Upstream scene to edit. If absent, the widget constructs a default scene. |
| `scene_json` | hidden widget `STRING` | widget state | Canonical JSON mutated by the editor widget. |
| `scene` | `SA3D_SCENE` | output | Edited validated scene object. |
| `scene_json` | `STRING` | output | Canonical serialized JSON. |
| `validation_report` | `STRING` | output | Validation report. |
| `scene_hash` | `STRING` | output | Canonical scene hash. |

The widget may use WebGPU when available and must fall back to WebGL2. Editing is asynchronous and interactive, but execution depends only on serialized `scene_json`.

### 8.3 `SA3DRenderPasses`

Renders synchronized conditioning passes from a validated scene.

| Socket/key | Type | Required | Behavior |
|---|---:|---:|---|
| `scene` | `SA3D_SCENE` | yes | Input scene. |
| `camera_id` | `STRING` | yes | Camera selector; empty means `active_camera` or first camera. |
| `width` | `INT` | yes | Override width; `0` uses pass/scene resolution. |
| `height` | `INT` | yes | Override height; `0` uses pass/scene resolution. |
| `render_rgb` | `BOOLEAN` | yes | Enable RGB output. |
| `render_depth` | `BOOLEAN` | yes | Enable depth output. |
| `render_camera_normals` | `BOOLEAN` | yes | Enable camera-space normals output. |
| `render_world_normals` | `BOOLEAN` | yes | Enable world-space normals output. |
| `render_instance_masks` | `BOOLEAN` | yes | Enable per-entity mask batch. |
| `render_keypoints` | `BOOLEAN` | yes | Enable keypoint projection. |
| `keypoint_layout` | combo: `openpose_18`, `dwpose_134` | yes, default `openpose_18` | Select projected keypoint layout. |
| `rgb` | `IMAGE` | output | RGB preview batch. |
| `depth` | `IMAGE` | output | Depth batch using the frozen depth encoding. |
| `camera_normals` | `IMAGE` | output | Camera-space normals batch. |
| `world_normals` | `IMAGE` | output | World-space normals batch. |
| `instance_masks` | `MASK` | output | One binary mask channel/frame per visible entity. |
| `keypoints_json` | `STRING` | output | Canonical OpenPose/DWPose-compatible frame JSON. |
| `pose_keypoint` | `POSE_KEYPOINT` | output | ComfyUI-compatible keypoint object using the native OpenPose frame convention. |
| `metadata_json` | `STRING` | output | Camera, lighting, pass, entity-ID, and scene-hash metadata. |

The output order and count must be stable for a stable scene hash. Disabled outputs still occupy their sockets; implementation may emit zero-sized or neutral batches only if ComfyUI requires materialized tensors, and this behavior must be documented in implementation.

### 8.4 `SA3DPoseImport`

Ingests a flat 2D pose or external pose JSON into the rig.

| Socket/key | Type | Required | Behavior |
|---|---:|---:|---|
| `scene` | `SA3D_SCENE` | yes | Input scene. |
| `pose_json` | `STRING` | optional | Source pose payload. At least one of `pose_json` or `pose_keypoint` must be supplied. |
| `pose_keypoint` | `POSE_KEYPOINT` | optional input | Native ComfyUI keypoint object adapter input. |
| `source_layout` | combo: `openpose_18`, `dwpose`, `mhr70`, `kimodo` | yes | Interpretation of source keypoints/rig data. |
| `actor_id` | `STRING` | yes | Target actor. Empty means first actor. |
| `depth_hint` | `FLOAT` | yes | Ambiguous depth placement hint for 2D-to-3D lifting. |
| `scene` | `SA3D_SCENE` | output | Updated scene. |
| `scene_json` | `STRING` | output | Canonical JSON. |
| `validation_report` | `STRING` | output | Import/validation report. |

MVP supports a single actor and deterministic ambiguity resolution. Multi-person lifting is GATE 4 scope.

### 8.5 `SA3DSceneExport`

Exports canonical JSON or GLB interchange artifacts.

| Socket/key | Type | Required | Behavior |
|---|---:|---:|---|
| `scene` | `SA3D_SCENE` | yes | Input scene. |
| `format` | combo: `scene_json`, `glb` | yes | Export artifact type. |
| `include_skeleton` | `BOOLEAN` | yes | Embed/attach skeleton data where the format supports it. |
| `output_path` | `STRING` | yes | Local output path inside ComfyUI output or a user-selected export directory. |
| `artifact_path` | `STRING` | output | Written path. |
| `scene_hash` | `STRING` | output | Canonical input scene hash. |
| `export_report` | `STRING` | output | Export validation and conversion report. |

GLB export uses canonical glTF coordinates directly. Blender/UE conversion happens only in bridge/export adapters.

### 8.6 `SA3DBlenderSync` — optional bridge package

The Blender sync node is not part of the minimal core runtime. It communicates with an external Blender process through the bridge contract in section 11.

| Socket/key | Type | Required | Behavior |
|---|---:|---:|---|
| `scene` | `SA3D_SCENE` | yes | Input scene. |
| `endpoint` | `STRING` | yes | WebSocket endpoint, normally local. |
| `operation` | combo: `push_scene`, `pull_scene`, `render_passes`, `ping` | yes | Bridge operation. |
| `timeout_seconds` | `FLOAT` | yes | Maximum blocking wait. |
| `scene` | `SA3D_SCENE` | output | Returned or echoed scene. |
| `bridge_report` | `STRING` | output | JSON capability/operation result. |
| `passes_zip_path` | `STRING` | output | Optional local archive for returned pass files. |

### 8.7 Browser editor widget contract

The editor widget is state-driven rather than scene-object-driven:

1. Canonical scene JSON is parsed into an immutable editor state model.
2. Three.js objects are derived from that state for rendering.
3. Every pointer gesture, keyboard edit, pose-library application, camera edit, or IK drag produces a transaction against canonical state.
4. Continuous gestures may coalesce intermediate frames for performance, but pointer release commits one deterministic transaction.
5. Undo/redo operates on immutable scene revisions, not ad-hoc Three.js object mutations.
6. The widget writes canonical `scene_json` back to ComfyUI after every committed transaction and displays the resulting scene hash.
7. Execution never reads live Three.js object state.

The widget attempts WebGPU first and falls back to WebGL2 when WebGPU is unavailable or fails capability validation. The fallback must preserve interaction semantics even if visual quality differs. Browser rendering is a preview/conformance aid; it is not required for pass execution because the CPU rasterizer is the renderer of record.

## 9. Conditioning-pass contracts

### 9.0 CPU reference rasterization subset

The MVP CPU renderer implements a deliberately small, deterministic glTF/GLB subset rather than full PBR rendering:

- triangular static or linear-blend-skinned meshes;
- up to four joints and four weights per vertex;
- inverse-bind matrices from the source asset;
- `POSITION` and `NORMAL` vertex attributes;
- material base color and double-sided flag;
- opaque rendering only; alpha/masked/transmissive materials are out of MVP scope;
- ambient plus diffuse Lambert lighting from canonical directional and point lights; `spot` and `area_rect` are schema-reserved for later versions and are unsupported by the MVP CPU rasterizer;
- no textures required for the first CC0 verification mesh, though textured materials may be added after the vertical slice;
- no morph targets, skinning correctives, tangents, or glTF extensions in the MVP rasterizer.

Rasterization uses pixel centers, a fixed triangle fill rule, near-plane clipping, less-than depth comparison, and barycentric interpolation. Data passes (depth, normals, object ID) disable anti-aliasing. RGB preview uses fixed 2x2 supersampling with a box filter in the CPU reference renderer. Full glTF PBR parity is explicitly not an MVP requirement. Browser preview may look better than the CPU reference output, but it must use the same scene, camera, skeleton pose, object visibility, and pass semantics.

### 9.1 RGB preview

The CPU reference lighting model for version 1 is deliberately simple:

```text
linear_rgb = base_color * (ambient_color * ambient_intensity + Σ light_contribution)
directional_contribution = light_color * intensity * max(dot(n, -light_direction), 0)
point_contribution = light_color * intensity * max(dot(n, normalize(light_position - surface_position)), 0) / distance²
linear_rgb = clamp(linear_rgb, 0, 1)
```

Normals are evaluated in canonical world space for lighting. Linear-to-sRGB conversion uses the standard IEC piecewise curve per channel: `12.92c` for `c <= 0.0031308`, otherwise `1.055c^(1/2.4) - 0.055`, followed by fixed half-up quantization `floor(srgb01 * 255 + 0.5)` to 8-bit integer channels.

- Background comes from `environment.background_color`.
- CPU reference RGB uses fixed 2x2 supersampling with a box filter, exposure 1.0, and no additional tone-mapping curve.
- Renderer implementation/version and anti-aliasing policy must be recorded in metadata.
- To prevent hostile or accidental memory exhaustion, the CPU reference executor rejects images above `SA3D_MAX_RENDER_PIXELS` (default 4,194,304 pixels, approximately 2048x2048). This is an execution resource cap, not a schema validity constraint; operators may raise it explicitly for trusted local workloads.
- Output alpha is opaque for the MVP.

### 9.2 Depth

Canonical render depth is positive view-space distance in metres in front of the camera. It is not raw WebGL/WebGPU clip-space depth; clip-space conventions must not leak into the pass contract.

For PNG control-pass output, version 1 uses inverse linear near/far encoding:

```text
d = view-space metric depth
t = (clamp(d, near, far) - near) / (far - near)
x = 1 - t
N = 2^bit_depth - 1
geometry_pixel = 1 + floor(x * (N - 1) + 0.5)
background_pixel = 0
```

Therefore near geometry is white or near-white, far geometry approaches the smallest nonzero quantized value, and zero is reserved unambiguously for background. The exact near/far values, width, height, bit depth, camera matrices, quantization rule, and encoding identifier must be emitted in metadata. Optional EXR output may store unnormalized metric depth directly.

### 9.3 Camera-space normals

Camera-space normal axes are:

- `+X`: image right;
- `+Y`: image up;
- `+Z`: toward the camera.

Normal colors use:

```text
encoded_rgb = normal_camera_space * 0.5 + 0.5
integer_channel = floor(encoded_rgb * (2^bit_depth - 1) + 0.5)
background = [0, 0, 0]
```

This makes a front-facing surface approach `[0.5, 0.5, 1]`, consistent with OpenGL-style normal-map visualization. The encoded output is data, not sRGB color; its color space is `none` in the schema.

### 9.4 World-space normals

World-space normals use canonical world axes and the same `n * 0.5 + 0.5` packing. They are required capability for the MVP renderer; individual executions may enable or disable the pass through `render_world_normals`.

### 9.5 OpenPose/DWPose keypoints

Keypoints are emitted in pixel coordinates with top-left image origin. For a perspective camera, view-space point `(x_v, y_v, z_v)` has positive depth `d = -z_v` in front of the camera. With vertical FOV `fov_y`, aspect `a = width / height`, and focal term `f = 1 / tan(fov_y / 2)`:

```text
x_ndc = f x_v / (a d)
y_ndc = f y_v / d
px = (x_ndc + 1) * 0.5 * width
py = (1 - y_ndc) * 0.5 * height
```

For an orthographic camera with orthographic height `h_o` in metres and width `w_o = h_o * aspect`:

```text
x_ndc = x_v / (w_o / 2)
y_ndc = y_v / (h_o / 2)
px = (x_ndc + 1) * 0.5 * width
py = (1 - y_ndc) * 0.5 * height
```

The projection must use the same camera transform and intrinsics as raster passes. Keypoints outside image bounds are preserved with confidence/visibility metadata rather than silently discarded when the target format supports them. Version 1 uses binary scores: `1.0` when a declared anchor exists and projects in front of the camera; otherwise `0.0`. Joint-center anchors are often inside the skinned mesh, so depth occlusion must not zero them; occlusion/inference semantics may be added as separate metadata in a later revision. Fractional estimator confidence is only meaningful for imported 2D poses, not renderer-projected poses.

Version 1 output layout target is ComfyUI's OpenPose-style frame JSON: a list of frames containing `canvas_width`, `canvas_height`, and `people`. Each person uses flat `[x, y, score, ...]` arrays in absolute pixels:

- `pose_keypoints_2d`: 18 body keypoints / 54 numbers;
- `foot_keypoints_2d`: 6 foot keypoints / 18 numbers;
- `face_keypoints_2d`: 70 face keypoints / 210 numbers;
- `hand_right_keypoints_2d`: 21 right-hand keypoints / 63 numbers;
- `hand_left_keypoints_2d`: 21 left-hand keypoints / 63 numbers.

The version-1 body order is the 18-keypoint OpenPose order: nose, neck, right shoulder, right elbow, right wrist, left shoulder, left elbow, left wrist, right hip, right knee, right ankle, left hip, left knee, left ankle, right eye, left eye, right ear, left ear.

DWPose 134-keypoint transport uses the index ranges verified in ComfyUI's native pose implementation: `0-17` body in the same OpenPose order, `18-23` feet, `24-91` face landmarks, `92-112` right hand, and `113-133` left hand. The frame adapter places the 68 face landmarks plus right/left eye points into the 70-entry `face_keypoints_2d` array expected by ComfyUI. Keypoints unavailable from the declared skeleton anchor set are emitted at `[0, 0, 0]` with zero confidence. The render node adapts this canonical frame JSON into the `POSE_KEYPOINT` object exposed on its dedicated output socket.

### 9.6 Instance masks

Canonical scene entities carry nonzero integer `instance_id` values. Render implementations may create an integer object-ID buffer internally. ComfyUI node output is a deterministic `MASK` batch containing one binary mask per visible entity in stable sorted `(entity kind, instance_id, id)` order. Metadata maps each mask index to entity ID and instance ID.

### 9.7 Camera and lighting metadata

Metadata JSON must include at minimum:

- scene ID and canonical scene hash;
- camera ID, resolution, projection intrinsics, near/far;
- camera world matrix, inverse/view matrix, projection matrix, all in declared matrix layout;
- entity IDs, instance IDs, visibility, and mask ordering;
- light IDs, types, transforms, colors, intensities, and enable states;
- renderer implementation/version, coordinate-system declaration, pass encodings, and quantization parameters.

## 10. Canonical hashing and serialization

A scene hash is SHA-256 over the canonical JSON serialization of the semantic manifest. Version 1 uses JSON Canonicalization Scheme semantics:

- UTF-8;
- lexicographically sorted object keys;
- no insignificant whitespace;
- arrays preserve order;
- no `NaN` or infinities;
- shortest round-trip numeric representation;
- exactly one volatile field is excluded from the semantic hash in version 1: `provenance.created_at`; every other semantic field is included.

Implementation may use a vetted JCS library or a small deterministic canonicalizer with cross-language fixtures. Python and JavaScript must produce identical hashes for the same fixture.

## 11. Blender bridge contract

Blender is the first DCC bridge target. The bridge is optional and out-of-process. The version-1 desktop target is **Blender 5.2 LTS** (the current maintained LTS as of 2026-12-05); Blender 4.5 LTS may be supported opportunistically but is not the conformance target.

### 11.1 Process and license boundary

- Core package never imports `bpy`.
- Blender-side code runs inside Blender Python or a Blender subprocess.
- Communication uses local WebSocket JSON-RPC-style messages and/or GLB/USD files.
- Blender add-on code may require GPL-compatible distribution because of `bpy`; it is packaged and licensed separately from the permissive core. The exact packaging decision is deferred to GATE 4, but the process boundary is frozen now.

### 11.2 Capability negotiation

Every connection begins with:

```json
{
  "jsonrpc": "2.0",
  "id": "capability-1",
  "method": "sa3d.capabilities.get",
  "params": {}
}
```

The bridge response must report:

- bridge protocol version;
- Blender version;
- supported scene schema versions;
- supported import/export formats;
- whether rendering, camera sync, light sync, armature sync, and pose round-trip are available;
- coordinate conversion self-test result.

### 11.3 Version-1 methods

The logical method set is frozen as:

- `sa3d.capabilities.get`;
- `sa3d.scene.push`;
- `sa3d.scene.pull`;
- `sa3d.scene.ping`;
- `sa3d.render.request`;
- `sa3d.render.status`;
- `sa3d.render.fetch`.

Payloads reference canonical scene JSON or content-addressed GLB/USD files. Bridge responses include structured errors with machine-readable codes. Tests use mock WebSocket fixtures; no Blender executable is required in CI.

### 11.4 Blender conversion requirements

The bridge converts canonical transforms using section 6. It must preserve:

- actor/prop hierarchy;
- camera transforms and intrinsics;
- light transforms/colors/intensities;
- bone-local quaternion pose channels;
- asset and instance IDs.

It must not silently retarget, resample to Euler curves, or reorder quaternion components. If Blender representation requires Euler or matrix conversion internally, the bridge must round-trip back to canonical quaternions before returning scene state.

## 12. Unreal bridge contract

Unreal Engine 5.x is a later downstream bridge, not the first implementation target. The frozen shape is:

- external Unreal Editor process;
- Remote Control API or a small editor plugin exposing a project-local WebSocket/HTTP JSON contract;
- no Unreal runtime code in the core package;
- contract tests against recorded JSON fixtures because Unreal cannot run in Devin's VM.

Unreal conversion follows section 6. Unreal `root`, twist, IK helper, metacarpal, and extra spine/neck bones are auxiliary. The bridge must maintain explicit mapping tables and must not treat them as canonical humanoid roles. Because the canonical-to-Unreal basis change contains a handedness reflection, mesh interchange must explicitly handle triangle winding, normals/tangents, and skinning matrices; those geometry details belong in the bridge implementation, not in the canonical pose contract.

## 13. Directory layout

The implementation layout after `LOCK GATE 2` should be:

```text
poser/
  index.html                         # legacy prototype; not canonical runtime
  README.md
  LICENSE
  docs/
    RFC_ARCHITECTURE.md
    RESEARCH_MATRIX.md               # introduced by GATE 1 PR
  schemas/
    scene.schema.json
    bone_map.v1.json
    examples/
      minimal_scene.json
  src/
    poser_core/
      __init__.py
      coordinates.py                 # conversion matrices/quaternion helpers
      schema_validation.py           # structural + semantic validation
      scene.py                       # immutable canonical scene model
      skeleton.py                    # FK, bone maps, retarget helpers
      ik.py                          # analytic two-bone IK
      projection.py                  # camera/keypoint projection
      passes.py                      # pass contracts and metadata
      serialization.py               # canonical JSON + hashing
  comfyui_nodes/
    __init__.py
    scene_nodes.py                   # SA3D V3 node adapters
  web/
    sa3d_scene_editor/
      main.js
      viewport.js
      rig_controller.js
      conditioning_renderer.js
      styles.css
  bridges/
    blender/
      README.md                      # packaging/license boundary notes
      protocol.md                    # versioned message fixtures/docs
      mock_server.py                 # test fixture only; no bpy import
    unreal/
      README.md
      protocol.md
      mock_server.py                 # test fixture only
  tests/
    fixtures/
      scenes/
      poses/
      bridge/
    test_schema_validation.py
    test_coordinates.py
    test_projection.py
    test_ik.py
    test_serialization.py
    test_bridge_contracts.py
```

This layout is a contract for implementation, not permission to write production code before `LOCK GATE 2`.

## 14. Dependency and license policy

Core Python dependencies are limited to:

- Python standard library;
- `numpy` for vector/matrix math;
- `jsonschema` or `pydantic` for validation if needed.

The core must not require Torch, CUDA, `bpy`, OpenCV, PyOpenGL, or GPL libraries. The ComfyUI adapter may use host-provided Torch only to materialize `IMAGE`/`MASK` tensors because ComfyUI already supplies it; the repository must not pin or install its own Torch/CUDA wheels. Browser dependencies are vendored or locked npm assets with permissive licenses. Any GLB/glTF parser must be MIT/Apache/BSD/CC0 or written against open specifications.

ComfyUI itself is GPL-3.0. The suite is distributed as an independent plugin using public plugin interfaces; implementation must not copy ComfyUI GPL implementation code. This licensing posture should be reviewed conservatively before public distribution.

## 15. Validation layers

Version 1 validation has two layers.

### 15.1 Structural validation

JSON Schema validates:

- required fields;
- closed object shapes;
- enums and constant coordinate metadata;
- array lengths for vectors/quaternions/matrices;
- numeric ranges and integer types.

### 15.2 Semantic validation

A semantic validator must additionally check:

- quaternion norms within `1e-5` of 1;
- quaternion finite values and canonical sign normalization where required;
- no `NaN` or infinity anywhere;
- unique scene/entity/camera/light/skeleton/asset IDs;
- unique nonzero instance IDs among renderable entities;
- all `*_ref` fields resolve;
- actor pose bone names exist in the referenced skeleton;
- keypoint anchor bones exist in their owning skeleton, keypoint indexes are unique within a layout, and layout-specific index bounds are respected;
- bone parent graph is acyclic and has exactly one root per skeleton unless multi-root is explicitly versioned later;
- rest matrices are finite and orthonormal within tolerance when inverse-bind matrices are present;
- camera `far > near`;
- render-pass camera references resolve;
- `active_camera`, when present, references an existing camera;
- width/height overrides are positive or zero only where accepted;
- output format, bit-depth, and color-space combinations are legal: `png` requires 8/16-bit, `exr` requires 16/32-bit, and `json` must not declare raster bit depth;
- bundled assets have compatible license metadata.

## 16. GATE 3 acceptance criteria

The GATE 3 vertical slice is acceptable only when:

1. `schemas/scene.schema.json` validates with zero errors against its JSON Schema meta-schema.
2. `schemas/examples/minimal_scene.json` validates with zero errors against the scene schema.
3. Negative schema fixtures reject Euler-only pose state, missing coordinate metadata, invalid quaternion arrays, unresolved references, and non-finite numbers.
4. Coordinate conversion utilities pass `glTF/canonical <-> Blender <-> Unreal` round-trip tests within `1e-5`.
5. One CC0 rigged humanoid can be loaded, posed with FK and analytic limb IK, and serialized without manual viewport clicks.
6. The same serialized scene produces synchronized RGB, depth, camera-space and world-space normals, OpenPose keypoints, DWPose-layout output with explicit zero confidence for unavailable anchors, instance masks, and metadata outputs through the CPU reference renderer without any browser or manual viewport interaction.
7. Repeated executions of the same scene hash produce byte-identical metadata/keypoint outputs and pixel-identical CPU reference outputs for fixed integer resolutions; browser previews are allowed visual implementation differences but must use the same scene state.
8. Browser widget state and backend execution use the same canonical scene hash.
9. Core dependencies contain zero GPL runtime imports and no pinned conflicting PyTorch/CUDA wheels.
10. Blender bridge tests use mock JSON/WebSocket fixtures only.

## 17. Verification already performed for this RFC draft

Commands run in the GATE 2 branch (package installs shown in combined form):

```bash
python -m venv /c/Users/Administrator/repos/poser/.venv-gate2
/c/Users/Administrator/repos/poser/.venv-gate2/Scripts/python -m pip install -q jsonschema numpy
/c/Users/Administrator/repos/poser/.venv-gate2/Scripts/python - <<'PY'
import json
from pathlib import Path
import jsonschema
root=Path(r'C:\Users\Administrator\repos\poser')
schema=json.loads((root/'schemas/scene.schema.json').read_text())
jsonschema.Draft202012Validator.check_schema(schema)
print('schema meta-validation ok')
inst=json.loads((root/'schemas/examples/minimal_scene.json').read_text())
jsonschema.Draft202012Validator(schema).validate(inst)
print('example validation ok')
PY
```

Observed output:

```text
schema meta-validation ok
example validation ok
```

Additional contract self-checks run in the same disposable virtual environment:

```text
euler-only bone rejected: ok
missing coordinate system rejected: ok
three-component rotation rejected: ok
out-of-range quaternion rejected: ok
coordinate matrix self-check ok
bone map entries: 55
bone map/schema role parity: ok
```

The coordinate self-check verified canonical→Blender→canonical and canonical→Unreal→canonical vector round trips, canonical-forward semantic mappings (Blender `-Y`, Unreal `+X`), `det(M_B←C)=+1`, and `det(M_U←C)=-1`. No production implementation tests exist yet because GATE 2 is still a contract-only phase.

## 18. Open risks and decision points

1. **Rasterizer implementation risk:** the CPU reference rasterizer makes execution deterministic, but GATE 3 must implement clipping, skinning, barycentric interpolation, and golden-image tests carefully; browser WebGPU/WebGL previews may still differ visually across GPUs.
2. **ComfyUI output materialization:** disabled optional render outputs may still require tensors. Final behavior must follow ComfyUI V3 constraints without changing logical node I/O.
3. **Mixamo prefix variants:** normalize `mixamorig:`/`mixamorig` prefixes, but validate against real test assets before GATE 4.
4. **UE spine/metacarpal mapping:** UE5 has more skeleton structure than VRM. Retargeting must distribute rotation rather than force one-to-one bone identity.
5. **Depth precision:** PNG16 inverse-linear depth is ControlNet-friendly but not metric-lossless. EXR metric depth is the precision-preserving optional artifact.
6. **Blender licensing/package boundary:** the bridge process is frozen, but exact distribution packaging for Blender-side GPL-compatible code remains a GATE 4 decision.
7. **Canonical hash:** JCS semantics are frozen, but implementation must include cross-language fixtures because floating-point canonicalization is easy to get subtly wrong.

## 19. Sources consulted for contract decisions

- VRM 1.0 humanoid bone specification, `vrm-c/vrm-specification`, checked 2026-12-05.
- ComfyUI native `Load3D`, SAM3D pose/render, and pose-keypoint node implementations at `d88d77d`, inspected during GATE 1.
- WAS Node Suite 3D coordinate/pass conventions at `4de6fe0`, inspected during GATE 1.
- castcut quaternion rig-state architecture at `d445d543`, inspected during GATE 1.
- VNCCS Pose Studio/3D Factory browser viewport and conditioning-pass architecture at `fffc6ed`, inspected during GATE 1.
- Blender 5.2 LTS release/support documentation, Blender Rigify official manual, and MPFB2 license/extension documentation, checked 2026-12-05.
- Unreal Engine 5.9 Remote Control API documentation, checked 2026-12-05.
- Public UE5 mannequin skeleton lists and Mixamo skeleton maps; exact asset-level names remain subject to fixture validation because exporters vary.
