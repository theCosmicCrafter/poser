"""ComfyUI V3 adapter nodes for the canonical SA3D scene core.

The core is torch-independent. Torch is imported only when ComfyUI supplies it,
solely to materialize IMAGE/MASK tensors.
"""
from pathlib import Path
import json, sys
import numpy as np

# Support direct custom-node installation as well as source checkout execution.
try:
    from poser_core.scene import load_scene_json
    from poser_core.schema_validation import validate_scene
    from poser_core.serialization import canonical_json, scene_hash
    from poser_core.assets import load_scene_meshes
    from poser_core.runtime import render_scene
except ImportError:  # pragma: no cover - installation path fallback
    sys.path.insert(0,str(Path(__file__).parents[1]/'src'))
    from poser_core.scene import load_scene_json
    from poser_core.schema_validation import validate_scene
    from poser_core.serialization import canonical_json, scene_hash
    from poser_core.assets import load_scene_meshes
    from poser_core.runtime import render_scene

try:
    import torch
except ImportError:  # allows core contract tests outside ComfyUI
    torch=None
try:
    from comfy_api.latest import ComfyExtension, io
    from typing_extensions import override
except ImportError:  # ComfyUI host absent in unit-test environments
    ComfyExtension=object; io=None
    def override(x): return x

def tensor_image(arr):
    a=np.asarray(arr)
    if a.ndim==2: a=np.repeat(a[:,:,None],3,axis=2)
    if a.dtype in (np.uint8,np.uint16): a=a.astype(np.float32)/(255.0 if a.dtype==np.uint8 else 65535.0)
    else: a=np.clip(a.astype(np.float32),0,1)
    a=a[None,:,:,:]
    return torch.from_numpy(a.copy()).float() if torch is not None else a.astype(np.float32)

def tensor_mask(mask):
    a=np.asarray(mask,dtype=np.float32)[None]
    return torch.from_numpy(a.copy()).float() if torch is not None else a

def report_errors(errs):
    return 'ok' if not errs else '\n'.join(map(str,errs))

class SA3DSceneLoad(io.ComfyNode if io else object):
    @classmethod
    def define_schema(cls):
        return io.Schema(node_id='SA3DSceneLoad',display_name='SA3D Scene Load',category='SA3D/scene',description='Validate and load a canonical SA3D scene manifest.',inputs=[io.String.Input('scene_json',multiline=True,default=''),io.Boolean.Input('strict',default=True)],outputs=[io.Custom('SA3D_SCENE').Output('scene'),io.String.Output('validation_report'),io.String.Output('scene_hash')])
    @classmethod
    def execute(cls,scene_json,strict):
        scene=json.loads(scene_json); errs=validate_scene(scene)
        if strict and errs: raise ValueError(report_errors(errs))
        return io.NodeOutput(scene,report_errors(errs),scene_hash(scene))

class SA3DSceneEditor(io.ComfyNode if io else object):
    @classmethod
    def define_schema(cls):
        return io.Schema(node_id='SA3DSceneEditor',display_name='SA3D Scene Editor',category='SA3D/scene',description='Edit canonical scene JSON through the SA3D viewport widget.',inputs=[io.Custom('SA3D_SCENE').Input('scene',optional=True),io.String.Input('scene_json',multiline=True,default='')],outputs=[io.Custom('SA3D_SCENE').Output('scene'),io.String.Output('scene_json'),io.String.Output('validation_report'),io.String.Output('scene_hash')])
    @classmethod
    def execute(cls,scene=None,scene_json=''):
        if scene is None:
            if not scene_json.strip(): raise ValueError('scene input or scene_json is required')
            scene=json.loads(scene_json)
        errs=validate_scene(scene); text=canonical_json(scene)
        return io.NodeOutput(scene,text,report_errors(errs),scene_hash(scene))

class SA3DRenderPasses(io.ComfyNode if io else object):
    @classmethod
    def define_schema(cls):
        return io.Schema(node_id='SA3DRenderPasses',display_name='SA3D Render Passes',category='SA3D/render',description='Render synchronized deterministic conditioning passes with the CPU reference renderer.',inputs=[io.Custom('SA3D_SCENE').Input('scene'),io.String.Input('camera_id',default=''),io.Int.Input('width',default=512,min=1,max=8192),io.Int.Input('height',default=512,min=1,max=8192),io.Boolean.Input('render_rgb',default=True),io.Boolean.Input('render_depth',default=True),io.Boolean.Input('render_camera_normals',default=True),io.Boolean.Input('render_world_normals',default=True),io.Boolean.Input('render_instance_masks',default=True),io.Boolean.Input('render_keypoints',default=True),io.Combo.Input('keypoint_layout',options=['openpose_18','dwpose_134'],default='openpose_18')],outputs=[io.Image.Output('rgb'),io.Image.Output('depth'),io.Image.Output('camera_normals'),io.Image.Output('world_normals'),io.Mask.Output('instance_masks'),io.String.Output('keypoints_json'),io.Custom('POSE_KEYPOINT').Output('pose_keypoint'),io.String.Output('metadata_json')])
    @classmethod
    def execute(cls,scene,camera_id,width,height,render_rgb,render_depth,render_camera_normals,render_world_normals,render_instance_masks,render_keypoints,keypoint_layout):
        root=Path(__file__).parents[1]
        meshes=load_scene_meshes(scene,root)
        out=render_scene(scene,meshes,width,height,camera_id or None,keypoint_layout)
        z3=np.zeros((height,width,3),dtype=np.float32); zm=np.zeros((height,width),dtype=np.float32)
        rgb=tensor_image(out['rgb'] if render_rgb else z3)
        dep=tensor_image((out['depth'].astype(np.float32)/65535.0) if render_depth else z3)
        cn=tensor_image(out['camera_normals'] if render_camera_normals else z3)
        wn=tensor_image(out['world_normals'] if render_world_normals else z3)
        if render_instance_masks and out['instance_masks']:
            masks=np.stack([m['mask'] for m in out['instance_masks']]).astype(np.float32)
            mask=torch.from_numpy(masks).float() if torch is not None else masks
        else: mask=tensor_mask(zm)
        return io.NodeOutput(rgb,dep,cn,wn,mask,out['keypoints_json'] if render_keypoints else '[]',out['pose_keypoint'] if render_keypoints else [],out['metadata_json'])

class SA3DSceneExport(io.ComfyNode if io else object):
    @classmethod
    def define_schema(cls):
        return io.Schema(node_id='SA3DSceneExport',display_name='SA3D Scene Export',category='SA3D/scene',inputs=[io.Custom('SA3D_SCENE').Input('scene'),io.Combo.Input('format',options=['scene_json','glb'],default='scene_json'),io.Boolean.Input('include_skeleton',default=True),io.String.Input('output_path',default='sa3d_scene.json')],outputs=[io.String.Output('artifact_path'),io.String.Output('artifact_hash'),io.String.Output('export_report')])
    @classmethod
    def execute(cls,scene,format,include_skeleton,output_path):
        if format!='scene_json': raise NotImplementedError('GLB export is not implemented in the GATE 3 vertical slice')
        text=canonical_json(scene); p=Path(output_path); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(text+'\n',encoding='utf-8')
        import hashlib
        return io.NodeOutput(str(p),hashlib.sha256(text.encode()).hexdigest(),'ok')

if io:
    class SA3DExtension(ComfyExtension):
        @override
        async def get_node_list(self):
            return [SA3DSceneLoad,SA3DSceneEditor,SA3DRenderPasses,SA3DSceneExport]

async def comfy_entrypoint():
    if not io:
        raise RuntimeError('ComfyUI comfy_api is unavailable outside the ComfyUI host')
    return SA3DExtension()
