"""Regenerate the project-authored CC0 procedural humanoid GLB and scene fixture."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'src'))
from poser_core.procedural import humanoid_mesh,write_glb

root=Path(__file__).parents[1]
mesh,sk=humanoid_mesh()
asset_path=root/'assets/test/cc0-procedural-humanoid.glb'
write_glb(asset_path,mesh)
cam={'id':'camera-main','name':'Main validation camera','instance_id':1001,'transform':{'translation':[0,1.2,4],'rotation':[0,0,0,1],'scale':[1,1,1]},'projection':{'type':'perspective','fov_y_degrees':35,'near':.05,'far':100},'look_at':{'target':[0,1,0],'up':[0,1,0]}}
actor={'id':'actor-01','name':'CC0 procedural humanoid','instance_id':1,'asset_ref':'cc0-procedural-humanoid-glb','skeleton_ref':sk['id'],'transform':{'translation':[0,0,0],'rotation':[0,0,0,1],'scale':[1,1,1]},'pose':{'bones':{}},'visible':True}
asset={'id':'cc0-procedural-humanoid-glb','uri':'assets/test/cc0-procedural-humanoid.glb','kind':'glb','media_type':'model/gltf-binary','license':{'spdx':'CC0-1.0','redistribution':'bundled-permitted','url':'https://creativecommons.org/publicdomain/zero/1.0/'},'source':{'name':'Project-authored procedural test humanoid','revision':'gate-3'}}
pass_types=[('rgb-main','rgb_preview','png',8,'srgb'),('depth-main','depth','png',16,'none'),('normals-camera-main','normals_camera','png',8,'none'),('normals-world-main','normals_world','png',8,'none'),('masks-main','instance_mask','png',8,'none'),('keypoints-main','openpose_keypoints','json',None,'none')]
passes=[]
for pid,typ,fmt,bd,cs in pass_types:
    out={'format':fmt,'color_space':cs};
    if bd is not None: out['bit_depth']=bd
    passes.append({'id':pid,'type':typ,'camera_ref':'camera-main','enabled':True,'resolution':{'width':256,'height':256},'output':out})
scene={'version':1,'id':'cc0-procedural-vertical-slice','name':'CC0 procedural vertical slice','coordinate_system':{'handedness':'right','up_axis':'+Y','forward_axis':'+Z','unit':'meter','quaternion_order':'xyzw','matrix_layout':'column_major'},'assets':[asset],'skeletons':[sk],'bone_mappings':[],'entities':{'actors':[actor],'props':[]},'cameras':[cam],'active_camera':'camera-main','lights':[{'id':'key-light','type':'directional','transform':{'translation':[0,0,0],'rotation':[0,0,0,1],'scale':[1,1,1]},'color':[1,1,1],'intensity':1,'enabled':True,'cast_shadow':False}],'environment':{'ambient_color':[.05,.05,.05],'ambient_intensity':1},'render_passes':passes,'provenance':{'generator':{'name':'poser-tools-create-vertical-slice-fixture','version':'0.1.0'},'notes':'Project-authored CC0 procedural validation asset.'}}
out=root/'schemas/examples/procedural_vertical_slice.json'
out.write_text(json.dumps(scene,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
(root/'web/sa3d_scene_editor/procedural_vertical_slice.json').write_text(out.read_text(encoding='utf-8'),encoding='utf-8')
print(asset_path)
print(out)
