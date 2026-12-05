import copy, json, math
from pathlib import Path
import numpy as np
import pytest

from poser_core.schema_validation import validate_scene, validate_scene_or_raise
from poser_core.serialization import canonical_json, scene_hash
from poser_core.coordinates import *
from poser_core.procedural import humanoid_mesh, humanoid_skeleton
from poser_core.skeleton import forward_kinematics
from poser_core.ik import solve_two_bone_ik
from poser_core.projection import project_point
from poser_core.runtime import render_scene

ROOT=Path(__file__).parents[1]

def example():
    return json.loads((ROOT/'schemas/examples/minimal_scene.json').read_text(encoding='utf-8'))

def test_schema_and_negatives():
    s=example(); assert validate_scene(s)==[]
    bad=copy.deepcopy(s); del bad['coordinate_system']; assert validate_scene(bad)
    bad=copy.deepcopy(s); bad['entities']['actors'][0]['pose']['bones']['spine']={'euler':[0,0,0]}; assert validate_scene(bad)
    bad=copy.deepcopy(s); bad['entities']['actors'][0]['pose']['bones']['spine']['rotation']=[0,0,0]; assert validate_scene(bad)
    bad=copy.deepcopy(s); bad['entities']['actors'][0]['asset_ref']='missing'; assert validate_scene(bad)
    bad=copy.deepcopy(s); bad['entities']['actors'][0]['pose']['bones']['spine']['rotation']=[float('nan'),0,0,1]; assert validate_scene(bad)

def test_canonical_hash():
    s=example(); h=scene_hash(s)
    reordered=json.loads(canonical_json(s)); assert scene_hash(reordered)==h
    c=copy.deepcopy(s); c['provenance']['created_at']='2000-01-01T00:00:00Z'; assert scene_hash(c)==h
    c=copy.deepcopy(s); c['entities']['actors'][0]['pose']['bones']['spine']['rotation'][0]+=1e-6; assert scene_hash(c)!=h

def test_coordinate_roundtrips():
    rng=np.random.default_rng(7)
    for _ in range(20):
        v=rng.normal(size=3)
        assert np.linalg.norm(blender_to_canonical_vec(canonical_to_blender_vec(v))-v)<1e-12
        assert np.linalg.norm(unreal_to_canonical_vec(canonical_to_unreal_vec(v))-v)<1e-10
        axis=rng.normal(size=3); axis/=np.linalg.norm(axis); ang=float(rng.uniform(-3,3))
        q=np.array([*(axis*math.sin(ang/2)),math.cos(ang/2)])
        qb=blender_to_canonical_quat(canonical_to_blender_quat(q))
        qu=unreal_to_canonical_quat(canonical_to_unreal_quat(q))
        assert np.linalg.norm(quat_to_mat(qb)-quat_to_mat(q))<1e-10
        assert np.linalg.norm(quat_to_mat(qu)-quat_to_mat(q))<1e-10
    assert np.allclose(canonical_to_blender_vec([1,2,3]),[1,-3,2])
    assert np.allclose(canonical_to_unreal_vec([1,2,3]),[300,-100,200])

def make_scene():
    mesh,sk=humanoid_mesh()
    cam={'id':'cam','instance_id':100,'transform':{'translation':[0,1.2,4],'rotation':[0,0,0,1],'scale':[1,1,1]},'projection':{'type':'perspective','fov_y_degrees':35,'near':.05,'far':100},'look_at':{'target':[0,1,0],'up':[0,1,0]}}
    actor={'id':'actor','name':'actor','instance_id':1,'asset_ref':'asset','skeleton_ref':sk['id'],'transform':{'translation':[0,0,0],'rotation':[0,0,0,1],'scale':[1,1,1]},'pose':{'bones':{}},'visible':True}
    return {'version':1,'id':'test','coordinate_system':{'handedness':'right','up_axis':'+Y','forward_axis':'+Z','unit':'meter','quaternion_order':'xyzw','matrix_layout':'column_major'},'assets':[{'id':'asset','uri':'memory','kind':'glb','media_type':'model/gltf-binary','license':{'spdx':'CC0-1.0','redistribution':'bundled-permitted'},'source':{'name':'procedural','revision':'test'}}],'skeletons':[sk],'bone_mappings':[],'entities':{'actors':[actor],'props':[]},'cameras':[cam],'active_camera':'cam','lights':[{'id':'l','type':'directional','transform':{'translation':[0,0,0],'rotation':[0,0,0,1],'scale':[1,1,1]},'color':[1,1,1],'intensity':1,'enabled':True,'cast_shadow':False}],'environment':{'ambient_color':[.05,.05,.05],'ambient_intensity':1},'render_passes':[{'id':'rgb','type':'rgb_preview','camera_ref':'cam','enabled':True,'resolution':{'width':64,'height':64},'output':{'format':'png','bit_depth':8,'color_space':'srgb'}}],'provenance':{'generator':{'name':'test','version':'0'},'created_at':'2026-01-01T00:00:00Z'}},mesh

def test_projection_and_fk():
    mesh,sk=humanoid_mesh(); fk=forward_kinematics(sk)
    assert np.allclose(fk['leftLowerArm'][:3,3],[.42,1.48,0],atol=1e-8)
    cam={'transform':{'translation':[0,0,5],'rotation':[0,0,0,1],'scale':[1,1,1]},'projection':{'type':'perspective','fov_y_degrees':90,'near':.1,'far':10},'look_at':{'target':[0,0,0],'up':[0,1,0]}}
    xy,d=project_point(cam,[0,0,0],100,100); assert np.allclose(xy,[50,50]) and d==5

def test_renderer_deterministic_and_outputs():
    scene,mesh=make_scene()
    validate_scene_or_raise(scene)
    a=render_scene(scene,{'asset':[mesh]},64,64)
    b=render_scene(scene,{'asset':[mesh]},64,64)
    for k in ('rgb','depth','camera_normals','world_normals','instance_ids'):
        assert np.array_equal(a[k],b[k])
    assert a['rgb'].sum()>0 and a['depth'].max()>0 and a['instance_ids'].max()==1
    assert a['keypoints_json']==b['keypoints_json']
    frames=a['pose_keypoint']; p=frames[0]['people'][0]['pose_keypoints_2d']
    assert len(p)==54 and p[2]==1.0

def test_ik_reachable_and_clamped():
    sk=humanoid_skeleton(); pose={'bones':{}}; tr={'translation':[0,0,0],'rotation':[0,0,0,1],'scale':[1,1,1]}
    sol=solve_two_bone_ik(sk,pose,tr,'left_arm',[.35,1.25,0])
    for bn,ov in sol.items(): pose['bones'].setdefault(bn,{}).update(ov)
    fk=forward_kinematics(sk,pose,tr)
    assert np.linalg.norm(fk['leftHand'][:3,3]-np.array([.35,1.25,0]))<5e-2
    sol2=solve_two_bone_ik(sk,{'bones':{}},tr,'left_arm',[3,1,0])
    assert sol2 and all(np.isfinite(v['rotation']).all() for v in sol2.values())

def test_glb_roundtrip(tmp_path):
    from poser_core.procedural import write_glb
    from poser_core.glb import load_glb
    mesh,_=humanoid_mesh(); path=tmp_path/'humanoid.glb'; write_glb(path,mesh)
    loaded=load_glb(path)[0]
    assert np.allclose(loaded.positions,mesh.positions,atol=1e-6)
    assert np.array_equal(loaded.triangles,mesh.triangles)
    assert np.array_equal(loaded.joints,mesh.joints)
    assert np.allclose(loaded.inverse_bind,mesh.inverse_bind,atol=1e-6)

def test_bundled_vertical_slice_glb_scene_renders():
    from poser_core.glb import load_glb
    scene=json.loads((ROOT/'schemas/examples/procedural_vertical_slice.json').read_text(encoding='utf-8'))
    validate_scene_or_raise(scene)
    meshes=load_glb(ROOT/'assets/test/cc0-procedural-humanoid.glb')
    out=render_scene(scene,{'cc0-procedural-humanoid-glb':meshes},64,64)
    assert out['rgb'].sum()>0 and out['instance_ids'].max()==1
