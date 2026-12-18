# Poser

https://github.com/user-attachments/assets/1582b812-e429-464a-a0ce-68858dad4da0

A minimal, self-contained pose-composition tool for figures. Intended to build
composition references for image and video generation in ComfyUI (or similar
pipelines): arrange one or more stylized figures in a scene, set camera,
background, aspect ratio and resolution — then export a reference image (PNG)
or a scene file (JSON).

Standalone single-file app — no build step or external network dependency;
the required Three.js modules are vendored in this repository.

Try it: https://domg73.github.io/poser


## SA3D / ComfyUI scene suite

This repository now also contains the clean-room SA3D canonical scene core:

- `schemas/scene.schema.json` — versioned quaternion-only canonical scene contract.
- `src/poser_core/` — local-first Python/NumPy validation, coordinate conversion, FK/IK, GLB loading, keypoint projection, and deterministic CPU conditioning renderer.
- `comfyui_nodes/` — ComfyUI V3 adapter nodes for scene loading/editing/export, deterministic render passes, pose import/library export, and Blender synchronization.
- `web/sa3d_scene_editor/` — lightweight Three.js authoring preview with orbit camera controls, FK commits, MVP two-bone IK, and canonical scene hash display.
- `src/poser_core/pose_library.py` / `pose_import.py` — versioned pose-library JSON round trips and weak monocular OpenPose-to-IK ingestion.
- `src/poser_core/bridge.py` + `bridges/blender/` — core-safe out-of-process Blender file bridge contract and isolated Blender-hosted adapter; no `bpy` or GPL runtime import enters the core package.
- `assets/test/cc0-procedural-humanoid.glb` — project-authored CC0 procedural rigged humanoid used for deterministic tests.

Run the core verification suite:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e '.[test]'   # Windows
# or: .venv/bin/python -m pip install -e '.[test]'  # Linux/macOS
.venv/Scripts/python -m pytest -q   # Windows
# or: .venv/bin/python -m pytest -q  # Linux/macOS
```

The core package intentionally does not depend on Torch, CUDA, bpy, OpenCV, PyOpenGL, or GPL libraries. ComfyUI supplies Torch at runtime only for tensor materialization.

## What it is

- 3D preview of stylized figures on a grid
- Pose each figure (stand / supine / prone, joint poses, rotation, height, vertical position)
- Add cuboid blocks (color, width, length, height, rotation, vertical position, label) as composition placeholders
- Compose multiple figures side by side
- Control the camera (azimuth / elevation / distance, presets Front / Top / default)
- Set the scene (background, grid, spin)
- Export a reference image (PNG) at a chosen aspect ratio and megapixel level,
  or export/import the full scene (figures, blocks, camera, background, grid, spin, export settings) as JSON

## HUD

### Person
- **Chips** — quick switch between figures (active figure highlighted).
- **+ Person** — add a figure to the scene.
- **Delete** — remove the active figure (kept minimum: one).

### Orientation
- **Stand / Supine / Prone** — switch the active figure between standing upright and lying supine/prone.
- **↺ Reset pose** — reset the active figure's pose (joints, rotation, height, vertical position).
- **Invert motion** — reverse drag / slider directions (arm up vs down, leg up vs down).
- **Rotation** — yaw of the active figure (−180…180°).
- **Height** — height of the active figure (0.5…1.8).
- **Vertical position** — lift/position of the active figure (−1.5…1.5).

Direct manipulation in the viewport: drag the body to move the figure, drag a body ring to move it in the depth plane, drag a limb/joint hoop to pose it, and camera orbit via the scene.

### Blocks
- **Chips** — quick switch between blocks (active block highlighted).
- **+ Block / Delete block** — add a block / remove the active block.
- **Color** — red / blue / green / yellow / white.
- **Rotation / Width / Length / Height** — yaw and block dimensions.
- **Vertical position** — lift the block (−1.5…1.5).
- **Label** — optional name (e.g. "red car").

Direct manipulation in the viewport: drag the block body to move it across the floor, drag the yellow ring to rotate it, drag the yellow handle to raise/lower it.

### Camera
- **Azimuth** / **Elevation** / **Distance** — orbit parameters of the active camera.
- **Front / Top** — camera presets (front view, top-down view).
- **↺ Reset camera** — return to the default camera.

### Scene
- **Background** — dark / light / transparent.
- **Grid** — toggle the floor grid.
- **Spin** — toggle auto-rotation of the camera.
- **↺ Reset scene** — reset all figures, camera, background, grid and spin to defaults.

### Export
- **Aspect ratio** — 1:1, 2:3, 3:2, 3:4, 4:3, 9:16, 16:9, 21:9.
- **MP** — output resolution in megapixels (0.5…24).
- **Export PNG** — download a reference image of the scene (transparent background included).
- **Export JSON** — download the full scene as schema version 1: figures, blocks, camera, background, grid, spin and export dimensions.
- **Import JSON** — restore a scene file. Legacy files containing only figures and blocks remain accepted.
- **Clear saved scene** — remove the locally saved scene (localStorage) and reset everything.

The scene is automatically saved to localStorage and restored on reload.

## Controls in the viewport

- Drag the figure body to move it across the floor.
- Drag the body ring/feet marker to move it into the back/front plane.
- Drag a joint hoop to pose (rotate) the corresponding limb.
- Drag a figure ring to rotate it; drag a block body to move it, a yellow ring to rotate it, a yellow handle to raise/lower it.
- Wheel / right-mouse / two-finger — camera orbit, pan and zoom (standard OrbitControls).

## Notes

- Figures are stylized markers, not photoreal geometry — use the export as a composition reference.
- The tool does not generate imagery itself; it produces references that downstream tools (e.g. ComfyUI) can consume.

## Copyright

© 2026 Domenico Giuffrida (domg73)

## License

MIT
