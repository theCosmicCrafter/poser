import copy, json, math
from types import SimpleNamespace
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
from poser_core.runtime import render_scene, static_transform_mesh
from poser_core.renderer import render_mesh_instances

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

def test_multi_actor_and_prop_staging():
    from poser_core.glb import MeshData
    scene,mesh=make_scene()
    a2=copy.deepcopy(scene['entities']['actors'][0]); a2['id']='actor-2'; a2['instance_id']=2; a2['transform']['translation']=[.8,0,0]
    scene['entities']['actors'].append(a2)
    scene['assets'].append({'id':'cube','uri':'memory-cube','kind':'glb','media_type':'model/gltf-binary','license':{'spdx':'CC0-1.0','redistribution':'bundled-permitted'},'source':{'name':'test cube','revision':'test'}})
    scene['entities']['props'].append({'id':'cube-1','instance_id':50,'asset_ref':'cube','transform':{'translation':[0,0,-1],'rotation':[0,0,0,1],'scale':[1,1,1]},'visible':True})
    validate_scene_or_raise(scene)
    v=np.array([[-.1,0,-.1],[.1,0,-.1],[0,.2,.1]],float); n=np.zeros_like(v); n[:,2]=1
    cube=MeshData(v,n,np.array([[0,1,2]],dtype=np.int32),base_color=(1,0,0))
    out=render_scene(scene,{'asset':[mesh],'cube':[cube]},64,64)
    assert len(out['instance_masks'])==3
    assert {m['entity_ref'] for m in out['instance_masks']}=={'actor','actor-2','cube-1'}

def test_pose_library_roundtrip():
    from poser_core.pose_library import export_pose,import_pose
    scene,_=make_scene(); actor=scene['entities']['actors'][0]
    actor['pose']['bones']['spine']={'rotation':[0,0,.38268343,.92387953]}
    lib=export_pose(scene,'actor','test pose')
    actor['pose']['bones'].pop('spine')
    out,rep=import_pose(scene,lib,'actor')
    assert rep['applied']==['spine'] and np.allclose(out['entities']['actors'][0]['pose']['bones']['spine']['rotation'],[0,0,.38268343,.92387953])
    validate_scene_or_raise(out)

def test_image_pose_ingestion_backprojects_to_ik():
    from poser_core.pose_import import import_image_pose
    scene,_=make_scene(); cam=scene['cameras'][0]
    target=np.array([.35,1.25,0.]); xy,d=project_point(cam,target,64,64)
    flat=[0.0]*54; idx=7*3; flat[idx:idx+3]=[float(xy[0]),float(xy[1]),1.0]
    frames=[{'canvas_width':64,'canvas_height':64,'people':[{'pose_keypoints_2d':flat,'foot_keypoints_2d':[0.0]*18,'face_keypoints_2d':[0.0]*210,'hand_right_keypoints_2d':[0.0]*63,'hand_left_keypoints_2d':[0.0]*63}]}]
    out,rep=import_image_pose(scene,frames,'actor',depth_hint=float(d))
    assert 'left_arm' in rep['applied_chains']
    fk=forward_kinematics(out['skeletons'][0],out['entities']['actors'][0]['pose'],out['entities']['actors'][0]['transform'])
    assert np.linalg.norm(fk['leftHand'][:3,3]-target)<.08

def test_blender_file_bridge_mock_ipc(tmp_path):
    from poser_core.bridge import BlenderFileBridgeClient,MockBlenderBridgeServer,METHODS
    scene,_=make_scene(); client=BlenderFileBridgeClient(tmp_path); server=MockBlenderBridgeServer(tmp_path)
    def roundtrip(method,params=None):
        rid=client.send(method,params); assert server.process_once(); return client.receive(rid)
    caps=roundtrip('sa3d.capabilities.get'); assert set(caps['methods'])==METHODS
    assert roundtrip('sa3d.scene.ping')['ok'] is True
    pushed=roundtrip('sa3d.scene.push',{'scene':scene}); assert pushed['entities']==1
    pulled=roundtrip('sa3d.scene.pull')['scene']; assert pulled==scene
    job=roundtrip('sa3d.render.request',{'passes':['rgb','depth']})['job_id']
    assert roundtrip('sa3d.render.status',{'job_id':job})['status']=='complete'
    assert roundtrip('sa3d.render.fetch',{'job_id':job})['passes_zip_path'].endswith('.zip')

def test_adversarial_asset_traversal_rejected(tmp_path):
    from poser_core.assets import load_scene_meshes
    scene,_=make_scene(); scene['assets'][0]['uri']='../outside.glb'
    with pytest.raises(ValueError,match='escapes'):
        load_scene_meshes(scene,tmp_path)

def test_adversarial_glb_rejects_invalid_binary(tmp_path):
    from poser_core.glb import load_glb
    p=tmp_path/'bad.glb'; p.write_bytes(b'glTF'+b'\0'*100)
    with pytest.raises(Exception): load_glb(p)

def test_quaternion_multiplication_matches_matrix_composition():
    rng=np.random.default_rng(11)
    for _ in range(30):
        qs=[]
        for j in range(2):
            a=rng.normal(size=3); a/=np.linalg.norm(a); ang=rng.uniform(-3,3); qs.append(np.array([*a*np.sin(ang/2),np.cos(ang/2)]))
        v=rng.normal(size=3)
        assert np.allclose(quat_to_mat(quat_mul(qs[0],qs[1]))@v,(quat_to_mat(qs[0])@quat_to_mat(qs[1]))@v,atol=1e-10)

def test_bridge_error_response_is_structured(tmp_path):
    from poser_core.bridge import BlenderFileBridgeClient,MockBlenderBridgeServer
    c=BlenderFileBridgeClient(tmp_path); s=MockBlenderBridgeServer(tmp_path)
    rid=c.send('sa3d.render.status',{'job_id':'missing'}); assert s.process_once(); assert c.receive(rid)['status']=='missing'
    rid=c.send('sa3d.scene.pull'); assert s.process_once()
    with pytest.raises(RuntimeError): c.receive(rid)

def test_no_innerhtml_scene_injection_sink_in_editor():
    js=(ROOT/'web/sa3d_scene_editor/editor.js').read_text(encoding='utf-8')
    assert 'innerHTML' not in js and 'replaceChildren' in js

def test_known_axis_rotation_coordinate_conversion():
    a=math.sin(math.pi/4); q=[0,a,0,a]
    assert np.allclose(canonical_to_blender_quat(q),[0,0,a,a],atol=1e-10)
    assert np.allclose(canonical_to_unreal_quat(q),[0,0,-a,a],atol=1e-10)

def test_rigid_transform_coordinate_roundtrips():
    t=[1.2,-.4,2.5]; q=[0,math.sin(.4),0,math.cos(.4)]
    tb,qb=canonical_to_blender_transform(t,q); tc,qc=blender_to_canonical_transform(tb,qb)
    assert np.allclose(tc,t) and np.linalg.norm(quat_to_mat(qc)-quat_to_mat(q))<1e-10
    tu,qu_=canonical_to_unreal_transform(t,q); tc,qc=unreal_to_canonical_transform(tu,qu_)
    assert np.allclose(tc,t) and np.linalg.norm(quat_to_mat(qc)-quat_to_mat(q))<1e-10

def test_static_mesh_normal_uses_inverse_transpose_for_nonuniform_scale():
    mesh=SimpleNamespace(positions=np.array([[0.,0.,0.]]),normals=np.array([[1.,0.,0.]]),triangles=np.array([[0,0,0]]),joints=None,weights=None,inverse_bind=None,base_color=(1,1,1),joint_names=None)
    pos,norm=static_transform_mesh(mesh,{'translation':[0,0,0],'rotation':[0,0,0,1],'scale':[2,1,1]})
    assert np.allclose(norm[0],[1,0,0])

def test_renderer_background_contract_and_orthographic_support():
    tri=np.array([[0,1,2]]); pos=np.array([[-.2,-.2,0],[.2,-.2,0],[0,.2,0]]); norm=np.tile(np.array([[0.,0.,1.]]),(3,1))
    inst=[(pos,norm,tri,(1,1,1),7)]
    cam={'transform':{'translation':[0,0,2],'rotation':[0,0,0,1]},'projection':{'type':'orthographic','ortho_height':2,'near':.1,'far':10}}
    rr=render_mesh_instances(inst,cam,16,16,[],ambient=(0,0,0),background=(.2,.4,.6))
    empty=rr.depth_metric==np.inf
    assert empty.any()
    assert np.all(rr.camera_normals[empty]==0) and np.all(rr.world_normals[empty]==0)
    assert not np.all(rr.rgb[empty]==0)

def test_near_plane_clipping_renders_crossing_triangle():
    pos=np.array([[-.5,-.5,-1.0],[.5,-.5,-1.0],[0,.5,0.8]])
    norm=np.tile(np.array([[0.,0.,1.]]),(3,1)); tri=np.array([[0,1,2]])
    cam={'transform':{'translation':[0,0,0],'rotation':[0,0,0,1]},'projection':{'type':'perspective','fov_y_degrees':60,'near':.5,'far':10}}
    rr=render_mesh_instances([(pos,norm,tri,(1,1,1),9)],cam,24,24,[],ambient=(1,1,1))
    assert np.isfinite(rr.depth_metric).any()

def test_canonical_json_uses_ecmascript_number_format():
    cases={0.0:'0',-0.0:'0',1.0:'1',0.1:'0.1',1e-6:'0.000001',1e-7:'1e-7',1e20:'100000000000000000000',1e21:'1e+21'}
    for value,expected in cases.items(): assert canonical_json(value)==expected

def test_dwpose_layout_falls_back_to_shared_body_indices():
    scene,mesh=make_scene()
    out=render_scene(scene,{'asset':[mesh]},64,64,keypoint_layout='dwpose_134')
    body=out['pose_keypoint'][0]['people'][0]['pose_keypoints_2d']
    assert len(body)==54 and any(body[i+2]>0 for i in range(0,len(body),3))
    assert not any(out['pose_keypoint'][0]['people'][0]['face_keypoints_2d'])

def test_actor_forward_semantic_axis_conversion():
    assert np.allclose(canonical_to_blender_vec([0,0,1]),[0,-1,0])
    assert np.allclose(canonical_to_unreal_vec([0,0,1]),[100,0,0])
