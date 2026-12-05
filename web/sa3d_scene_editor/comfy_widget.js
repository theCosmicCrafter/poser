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
      const node = this;
      const sceneWidget = () => node.widgets?.find((w) => w.name === "scene_json");
      const key = `sa3d.sceneEditor.${node.id}`;
      node._sa3dSeenUpdate = 0;
      node.addWidget("button", "Open SA3D viewport editor", null, () => {
        const value = sceneWidget()?.value || "";
        try {
          localStorage.setItem(key, JSON.stringify({ scene_json: value, updated: Date.now() }));
          window.open(`/extensions/poser/sa3d_scene_editor/index.html?sync=${encodeURIComponent(key)}`, `sa3d_editor_${node.id}`);
        } catch (e) {
          alert(`SA3D editor could not synchronize scene_json through localStorage: ${e.message}`);
        }
      });
      node._sa3dSyncTimer = setInterval(() => {
        const raw = localStorage.getItem(key);
        if (!raw) return;
        try {
          const payload = JSON.parse(raw);
          const w = sceneWidget();
          if (!w || !payload.scene_json || payload.updated <= node._sa3dSeenUpdate) return;
          if (w.value !== payload.scene_json) {
            w.value = payload.scene_json;
            w.callback?.(payload.scene_json);
            node.setDirtyCanvas?.(true, true);
          }
          node._sa3dSeenUpdate = payload.updated;
        } catch (_) { /* ignore partial localStorage writes */ }
      }, 500);
    };
    const removed = nodeType.prototype.onRemoved;
    nodeType.prototype.onRemoved = function () {
      clearInterval(this._sa3dSyncTimer);
      removed?.apply(this, arguments);
    };
  },
});
