"""ComfyUI V3 adapter nodes for the canonical SA3D scene core.

The core is torch-independent. Torch is imported only when ComfyUI supplies it,
solely to materialize IMAGE/MASK tensors.
"""
from pathlib import Path
import json, sys, os
import numpy as np

# Support direct custom-node installation as well as source checkout execution.
try:
    from poser_core.scene import load_scene_json
    from poser_core.schema_validation import validate_scene
    from poser_core.serialization import canonical_json, scene_hash
    from poser_core.assets import load_scene_meshes
    from poser_core.runtime import render_scene
    from poser_core.pose_library import export_pose, export_pose_json, import_pose
    from poser_core.pose_import import import_image_pose
    from poser_core.bridge import BlenderFileBridgeClient
except ImportError:  # pragma: no cover - installation path fallback
    sys.path.insert(0,str(Path(__file__).parents[1]/'src'))
    from poser_core.scene import load_scene_json
    from poser_core.schema_validation import validate_scene
    from poser_core.serialization import canonical_json, scene_hash
    from poser_core.assets import load_scene_meshes
    from poser_core.runtime import render_scene
    from poser_core.pose_library import export_pose, export_pose_json, import_pose
    from poser_core.pose_import import import_image_pose
    from poser_core.bridge import BlenderFileBridgeClient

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


def parse_json_limited(text,label='JSON',env_var='SA3D_MAX_SCENE_JSON_BYTES',default=16*1024*1024):
    limit=int(os.environ.get(env_var,default))
    if len(text.encode('utf-8'))>limit: raise ValueError(f'{label} exceeds {env_var}={limit} bytes')
    return json.loads(text)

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
        scene=parse_json_limited(scene_json,'scene_json'); errs=validate_scene(scene)
        if strict and errs: raise ValueError(report_errors(errs))
        return io.NodeOutput(scene,report_errors(errs),scene_hash(scene))

class SA3DSceneEditor(io.ComfyNode if io else object):
    @classmethod
    def define_schema(cls):
        return io.Schema(node_id='SA3DSceneEditor',display_name='SA3D Scene Editor',category='SA3D/scene',description='Edit canonical scene JSON through the SA3D viewport widget.',inputs=[io.Custom('SA3D_SCENE').Input('scene',optional=True),io.String.Input('scene_json',multiline=True,default='')],outputs=[io.Custom('SA3D_SCENE').Output('scene'),io.String.Output('scene_json'),io.String.Output('validation_report'),io.String.Output('scene_hash')])
    @classmethod
    def execute(cls,scene=None,scene_json=''):
        if scene_json.strip(): scene=parse_json_limited(scene_json,'scene_json')
        elif scene is None: raise ValueError('scene input or scene_json is required')
        errs=validate_scene(scene); text=canonical_json(scene)
        return io.NodeOutput(scene,text,report_errors(errs),scene_hash(scene))

class SA3DRenderPasses(io.ComfyNode if io else object):
    @classmethod
    def define_schema(cls):
        return io.Schema(node_id='SA3DRenderPasses',display_name='SA3D Render Passes',category='SA3D/render',description='Render synchronized deterministic conditioning passes with the CPU reference renderer.',inputs=[io.Custom('SA3D_SCENE').Input('scene'),io.String.Input('camera_id',default=''),io.Int.Input('width',default=0,min=0,max=8192),io.Int.Input('height',default=0,min=0,max=8192),io.Boolean.Input('render_rgb',default=True),io.Boolean.Input('render_depth',default=True),io.Boolean.Input('render_camera_normals',default=True),io.Boolean.Input('render_world_normals',default=True),io.Boolean.Input('render_instance_masks',default=True),io.Boolean.Input('render_keypoints',default=True),io.Combo.Input('keypoint_layout',options=['openpose_18','dwpose_134'],default='openpose_18')],outputs=[io.Image.Output('rgb'),io.Image.Output('depth'),io.Image.Output('camera_normals'),io.Image.Output('world_normals'),io.Mask.Output('instance_masks'),io.String.Output('keypoints_json'),io.Custom('POSE_KEYPOINT').Output('pose_keypoint'),io.String.Output('metadata_json')])
    @classmethod
    def execute(cls,scene,camera_id,width,height,render_rgb,render_depth,render_camera_normals,render_world_normals,render_instance_masks,render_keypoints,keypoint_layout):
        root=Path(__file__).parents[1]
        meshes=load_scene_meshes(scene,root)
        out=render_scene(scene,meshes,width,height,camera_id or None,keypoint_layout)
        actual_h,actual_w=out['rgb'].shape[:2]
        z3=np.zeros((actual_h,actual_w,3),dtype=np.float32); zm=np.zeros((actual_h,actual_w),dtype=np.float32)
        rgb=tensor_image(out['rgb'] if render_rgb else z3)
        dep=tensor_image((out['depth'].astype(np.float32)/65535.0) if render_depth else z3)
        cn=tensor_image(out['camera_normals'] if render_camera_normals else z3)
        wn=tensor_image(out['world_normals'] if render_world_normals else z3)
        if render_instance_masks and out['instance_masks']:
            masks=np.stack([m['mask'] for m in out['instance_masks']]).astype(np.float32)
            mask=torch.from_numpy(masks).float() if torch is not None else masks
        else: mask=tensor_mask(zm)
        return io.NodeOutput(rgb,dep,cn,wn,mask,out['keypoints_json'] if render_keypoints else '[]',out['pose_keypoint'] if render_keypoints else [],out['metadata_json'])

class SA3DPoseImport(io.ComfyNode if io else object):
    @classmethod
    def define_schema(cls):
        return io.Schema(node_id='SA3DPoseImport',display_name='SA3D Pose Import',category='SA3D/pose',description='Import a pose library document or weakly lift OpenPose keypoints into MVP limb IK.',inputs=[io.Custom('SA3D_SCENE').Input('scene'),io.String.Input('pose_json',multiline=True,default='',optional=True),io.Custom('POSE_KEYPOINT').Input('pose_keypoint',optional=True),io.Combo.Input('source_layout',options=['openpose_18','dwpose','mhr70','kimodo'],default='openpose_18'),io.String.Input('actor_id',default=''),io.Float.Input('depth_hint',default=4.0,min=.01,max=100.0)],outputs=[io.Custom('SA3D_SCENE').Output('scene'),io.String.Output('scene_json'),io.String.Output('import_report')])
    @classmethod
    def execute(cls,scene,pose_json='',pose_keypoint=None,source_layout='openpose_18',actor_id='',depth_hint=4.0):
        aid=actor_id or scene['entities']['actors'][0]['id']
        if pose_keypoint is not None:
            if source_layout not in ('openpose_18','dwpose'): raise NotImplementedError(f'{source_layout} pose ingestion is not implemented; refusing to guess keypoint indices')
            out,rep=import_image_pose(scene,pose_keypoint,aid,depth_hint=depth_hint)
        elif pose_json.strip():
            out,rep=import_pose(scene,parse_json_limited(pose_json,'pose_json','SA3D_MAX_POSE_JSON_BYTES',4*1024*1024),aid)
        else: raise ValueError('pose_json or pose_keypoint is required')
        return io.NodeOutput(out,canonical_json(out),json.dumps(rep,sort_keys=True,separators=(',',':')))

class SA3DPoseLibraryExport(io.ComfyNode if io else object):
    @classmethod
    def define_schema(cls):
        return io.Schema(node_id='SA3DPoseLibraryExport',display_name='SA3D Pose Library Export',category='SA3D/pose',inputs=[io.Custom('SA3D_SCENE').Input('scene'),io.String.Input('actor_id',default=''),io.String.Input('pose_name',default='')],outputs=[io.String.Output('pose_json'),io.String.Output('pose_report')])
    @classmethod
    def execute(cls,scene,actor_id='',pose_name=''):
        aid=actor_id or scene['entities']['actors'][0]['id']
        return io.NodeOutput(export_pose_json(scene,aid,pose_name or None),json.dumps({'actor_id':aid,'format':'sa3d.pose_library.v1'},sort_keys=True))


class SA3DBlenderSync(io.ComfyNode if io else object):
    @classmethod
    def define_schema(cls):
        return io.Schema(node_id='SA3DBlenderSync',display_name='SA3D Blender Sync',category='SA3D/bridge',description='Optional out-of-process Blender file bridge. The core never imports bpy.',inputs=[io.Custom('SA3D_SCENE').Input('scene',optional=True),io.String.Input('endpoint',default='sa3d_bridge'),io.Combo.Input('operation',options=['capabilities','ping','push','pull','render'],default='ping'),io.Float.Input('timeout',default=10.0,min=.1,max=120.0)],outputs=[io.Custom('SA3D_SCENE').Output('scene'),io.String.Output('bridge_report'),io.String.Output('passes_zip_path')])
    @classmethod
    def execute(cls,scene=None,endpoint='sa3d_bridge',operation='ping',timeout=10.0):
        client=BlenderFileBridgeClient(safe_local_relative_path(endpoint,label='endpoint')); method={'capabilities':'sa3d.capabilities.get','ping':'sa3d.scene.ping','push':'sa3d.scene.push','pull':'sa3d.scene.pull','render':'sa3d.render.request'}[operation]
        params={}
        if operation=='push':
            if scene is None: raise ValueError('scene input is required for push')
            errs=validate_scene(scene)
            if errs: raise ValueError('refusing to push invalid scene: '+report_errors(errs))
            params={'scene':scene}
        result=client.call(method,params,timeout)
        if operation=='pull':
            scene=result['scene']; errs=validate_scene(scene)
            if errs: raise ValueError('bridge returned invalid scene: '+report_errors(errs))

        return io.NodeOutput(scene,json.dumps(result,sort_keys=True,separators=(',',':')),result.get('passes_zip_path',''))


def safe_local_relative_path(path_value,root=None,label='path'):
    root=Path(root or Path.cwd()).resolve(); p=Path(path_value)
    if p.is_absolute() or '..' in p.parts: raise ValueError(f'{label} must stay relative to the ComfyUI working directory')
    out=(root/p).resolve()
    try: out.relative_to(root)
    except ValueError: raise ValueError(f'{label} escapes the ComfyUI working directory') from None
    return out

def safe_output_path(output_path,root=None):
    return safe_local_relative_path(output_path,root,'output_path')


class SA3DSceneExport(io.ComfyNode if io else object):
    @classmethod
    def define_schema(cls):
        return io.Schema(node_id='SA3DSceneExport',display_name='SA3D Scene Export',category='SA3D/scene',inputs=[io.Custom('SA3D_SCENE').Input('scene'),io.Combo.Input('format',options=['scene_json','glb'],default='scene_json'),io.Boolean.Input('include_skeleton',default=True),io.String.Input('output_path',default='sa3d_scene.json')],outputs=[io.String.Output('artifact_path'),io.String.Output('artifact_hash'),io.String.Output('export_report')])
    @classmethod
    def execute(cls,scene,format,include_skeleton,output_path):
        if format!='scene_json': raise NotImplementedError('GLB export is not implemented in the GATE 3 vertical slice')
        text=canonical_json(scene); p=safe_output_path(output_path); p.parent.mkdir(parents=True,exist_ok=True); tmp=p.with_name(p.name+'.tmp'); tmp.write_text(text+chr(10),encoding='utf-8'); tmp.replace(p)
        import hashlib
        return io.NodeOutput(str(p),hashlib.sha256(text.encode()).hexdigest(),'ok')

if io:
    class SA3DExtension(ComfyExtension):
        @override
        async def get_node_list(self):
            return [SA3DSceneLoad,SA3DSceneEditor,SA3DRenderPasses,SA3DPoseImport,SA3DPoseLibraryExport,SA3DBlenderSync,SA3DSceneExport]

async def comfy_entrypoint():
    if not io:
        raise RuntimeError('ComfyUI comfy_api is unavailable outside the ComfyUI host')
    return SA3DExtension()
