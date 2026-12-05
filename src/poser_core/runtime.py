"""Deterministic conditioning-pass execution pipeline."""
import json, os
import numpy as np
from .skeleton import forward_kinematics,keypoint_anchor_positions
from .keypoints import anchors_from_keypoints,build_pose_frames
from .renderer import skin_mesh,render_mesh_instances,normal_transform
from .serialization import scene_hash
from .coordinates import trs_matrix, quat_to_mat
from .projection import camera_world, world_to_camera

def static_transform_mesh(mesh,transform):
    m=trs_matrix(transform['translation'],transform['rotation'],transform.get('scale',[1,1,1]))
    hp=np.c_[mesh.positions,np.ones(len(mesh.positions))]
    pos=(m@hp.T).T[:,:3]
    nm=normal_transform(m)
    norm=mesh.normals@nm.T
    ln=np.linalg.norm(norm,axis=1,keepdims=True); norm=np.divide(norm,ln,out=np.zeros_like(norm),where=ln>0)
    return pos,norm

def actor_mesh_instances(scene,meshes_by_asset,keypoint_layout='openpose_18'):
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
            kps=keypoint_anchor_positions(sk,fk,keypoint_layout)
            if keypoint_layout=='dwpose_134' and not kps:
                # DWPose body indices 0-17 intentionally mirror the OpenPose body subset
                # used by this schema; unavailable foot/face/hand ranges remain zero.
                kps=keypoint_anchor_positions(sk,fk,'openpose_18')
            anchors.append(anchors_from_keypoints(kps))
        for mesh in meshes:
            if sk and mesh.joints is not None:
                names=mesh.joint_names or [b['name'] for b in sk['bones']]
                try: ordered=[fk[n] for n in names]
                except KeyError as e: raise ValueError(f'GLB skin joint {e.args[0]} has no canonical skeleton bone') from None
                pos,norm=skin_mesh(mesh,ordered)
            else:
                pos,norm=static_transform_mesh(mesh,actor.get('transform'))
            instances.append((pos,norm,mesh.triangles,mesh.base_color,actor.get('instance_id',1)))
    for prop in scene.get('entities',{}).get('props',[]):
        if not prop.get('visible',True): continue
        for mesh in meshes_by_asset.get(prop['asset_ref'],[]):
            pos,norm=static_transform_mesh(mesh,prop['transform'])
            instances.append((pos,norm,mesh.triangles,mesh.base_color,prop.get('instance_id',1)))
    return instances,fks,anchors

def render_scene(scene,meshes_by_asset,width=None,height=None,camera_id=None,keypoint_layout='openpose_18'):
    camid=camera_id or scene.get('active_camera') or scene['render_passes'][0]['camera_ref']
    cam=next(c for c in scene['cameras'] if c['id']==camid)
    rp=next((p for p in scene['render_passes'] if p.get('camera_ref')==camid and p.get('resolution')),{})
    width=int(width or rp.get('resolution',{}).get('width',512)); height=int(height or rp.get('resolution',{}).get('height',512))
    max_pixels=int(os.environ.get('SA3D_MAX_RENDER_PIXELS',4194304))
    if width*height>max_pixels: raise ValueError(f'render resolution {width}x{height} exceeds SA3D_MAX_RENDER_PIXELS={max_pixels}')
    instances,fks,anchors=actor_mesh_instances(scene,meshes_by_asset,keypoint_layout)
    rr=render_mesh_instances(instances,cam,width,height,scene.get('lights',[]),np.asarray(scene.get('environment',{}).get('ambient_color',[.03,.03,.03]))*float(scene.get('environment',{}).get('ambient_intensity',1)),scene.get('environment',{}).get('background_color',[0,0,0]))
    frames=build_pose_frames(anchors,cam,width,height,keypoint_layout)
    actors=scene.get('entities',{}).get('actors',[])
    props=scene.get('entities',{}).get('props',[])
    masks=[]
    staged=[('actor',a) for a in actors if a.get('visible',True)]+[('prop',p) for p in props if p.get('visible',True)]
    for kind,a in sorted(staged,key=lambda x:(x[0],x[1].get('instance_id',0),x[1].get('id',''))):
        masks.append({'entity_ref':a['id'],'instance_id':a.get('instance_id'),'mask':(rr.instance_ids==a.get('instance_id'))})
    pr=cam['projection']
    meta={'scene_hash':scene_hash(scene),'camera_ref':camid,'width':width,'height':height,'passes':['rgb','depth','camera_normals','world_normals','instance_masks','keypoints'],'keypoint_layout':keypoint_layout,'camera':{'projection':pr,'world_matrix':camera_world(cam).tolist(),'view_matrix':world_to_camera(cam).tolist()},'encodings':{'depth':'one_minus_linear_near_far','normals':'n_times_0_5_plus_0_5','depth_background':0,'normal_background':[0,0,0]},'instance_order':[{'entity_ref':m['entity_ref'],'instance_id':m['instance_id']} for m in masks],'lights':[{'id':l.get('id'),'type':l.get('type'),'intensity':l.get('intensity'),'enabled':l.get('enabled')} for l in scene.get('lights',[])],'renderer':{'name':'poser_core.numpy_cpu','version':'0.1.0','rgb_aa':'2x2_box','data_aa':'none'}}
    return {'rgb':rr.rgb,'depth':rr.depth,'camera_normals':rr.camera_normals,'world_normals':rr.world_normals,'instance_ids':rr.instance_ids,'instance_masks':masks,'keypoints_json':json.dumps(frames,separators=(',',':'),sort_keys=True),'pose_keypoint':frames,'metadata_json':json.dumps(meta,separators=(',',':'),sort_keys=True),'depth_metric':rr.depth_metric}
