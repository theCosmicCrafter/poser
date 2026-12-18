// ComfyUI frontend extension scaffold for SA3DSceneEditor.
// The standalone editor is intentionally state-first: it reads/writes the same
// canonical scene_json that the backend validates and hashes.
import { app } from "../../../scripts/app.js";

app.registerExtension({
  name: "sa3d.sceneEditor",
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== "SA3DSceneEditor") return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      created?.apply(this, arguments);
      this.addWidget("button", "Open SA3D viewport editor", null, () => {
        window.open("/extensions/poser/sa3d_scene_editor/index.html", "sa3d_editor");
      });
    };
  },
});
