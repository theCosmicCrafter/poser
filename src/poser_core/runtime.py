"""Deterministic conditioning-pass execution pipeline."""
import json
import numpy as np
from .skeleton import forward_kinematics,keypoint_anchor_positions
from .keypoints import anchors_from_keypoints,build_pose_frames
from .renderer import skin_mesh,render_mesh_instances
from .serialization import scene_hash

def actor_mesh_instances(scene,meshes_by_asset):
    instances=[]; fks={}; anchors=[]
    skels={s['id']:s for s in scene.get('skeletons',[])}
    for actor in scene.get('entities',{}).get('actors',[]):
        if not actor.get('visible',True): continue
        meshes=meshes_by_asset.get(actor['asset_ref'])
        if not meshes: raise KeyError(f"no mesh data for asset {actor['asset_ref']}")
        sk=skels.get(actor.get('skeleton_ref'))
        fk=None
        if sk:
            fk=forward_kinematics(sk,actor.get('pose'),actor.get('transform'))
            fks[actor['id']]=fk
            anchors.append(anchors_from_keypoints(keypoint_anchor_positions(sk,fk,'openpose_18')))
        for mesh in meshes:
            if sk and mesh.joints is not None:
                ordered=[fk[b['name']] for b in sk['bones']]
                pos,norm=skin_mesh(mesh,ordered)
            else:
                # static mesh in asset coordinates transformed by actor matrix is outside MVP; assume canonical coordinates.
                pos,norm=np.asarray(mesh.positions),np.asarray(mesh.normals)
            instances.append((pos,norm,mesh.triangles,mesh.base_color,actor.get('instance_id',1)))
    return instances,fks,anchors

def render_scene(scene,meshes_by_asset,width=None,height=None,camera_id=None,keypoint_layout='openpose_18'):
    camid=camera_id or scene.get('active_camera') or scene['render_passes'][0]['camera_ref']
    cam=next(c for c in scene['cameras'] if c['id']==camid)
    rp=next((p for p in scene['render_passes'] if p.get('camera_ref')==camid and p.get('resolution')),{})
    width=int(width or rp.get('resolution',{}).get('width',512)); height=int(height or rp.get('resolution',{}).get('height',512))
    instances,fks,anchors=actor_mesh_instances(scene,meshes_by_asset)
    rr=render_mesh_instances(instances,cam,width,height,scene.get('lights',[]),np.asarray(scene.get('environment',{}).get('ambient_color',[.03,.03,.03]))*float(scene.get('environment',{}).get('ambient_intensity',1)))
    frames=build_pose_frames(anchors,cam,width,height)
    actors=scene.get('entities',{}).get('actors',[])
    masks=[]
    for a in sorted(actors,key=lambda x:(x.get('instance_id',0),x.get('id',''))):
        masks.append({'entity_ref':a['id'],'instance_id':a.get('instance_id'),'mask':(rr.instance_ids==a.get('instance_id'))})
    meta={'scene_hash':scene_hash(scene),'camera_ref':camid,'width':width,'height':height,'passes':['rgb','depth','camera_normals','world_normals','instance_masks','keypoints'],'keypoint_layout':keypoint_layout}
    return {'rgb':rr.rgb,'depth':rr.depth,'camera_normals':rr.camera_normals,'world_normals':rr.world_normals,'instance_ids':rr.instance_ids,'instance_masks':masks,'keypoints_json':json.dumps(frames,separators=(',',':'),sort_keys=True),'pose_keypoint':frames,'metadata_json':json.dumps(meta,separators=(',',':'),sort_keys=True),'depth_metric':rr.depth_metric}
