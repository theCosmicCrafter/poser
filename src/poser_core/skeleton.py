"""Skeleton graph, forward kinematics, and keypoint anchors."""
from __future__ import annotations
import numpy as np
from .coordinates import trs_matrix, quat_mul, quat_to_mat, mat_to_quat

def bone_map(skeleton): return {b['name']:b for b in skeleton.get('bones',[])}

def posed_local_transform(bone, pose_bones=None):
    t=dict(bone['rest_transform']); ov=(pose_bones or {}).get(bone['name'],{})
    for k in ('translation','rotation','scale'):
        if k in ov: t[k]=ov[k]
    return trs_matrix(t['translation'],t['rotation'],t.get('scale',[1,1,1]))

def forward_kinematics(skeleton, pose=None, actor_transform=None):
    """Return world 4x4 matrix per bone. Pose values are bone-local replacements."""
    bm=bone_map(skeleton); pose_bones=(pose or {}).get('bones',{})
    out={}
    def calc(name):
        if name in out: return out[name]
        b=bm[name]; local=posed_local_transform(b,pose_bones)
        parent=b.get('parent')
        world=(calc(parent)@local) if parent else local
        out[name]=world; return world
    for n in bm: calc(n)
    root=np.eye(4)
    if actor_transform: root=trs_matrix(actor_transform['translation'],actor_transform['rotation'],actor_transform.get('scale',[1,1,1]))
    return {n:root@m for n,m in out.items()}

def bone_world_positions(fk): return {n:m[:3,3].copy() for n,m in fk.items()}

def keypoint_anchor_positions(skeleton, fk, layout=None):
    result={}
    for ks in skeleton.get('keypoint_sets',[]):
        if layout and ks.get('layout')!=layout: continue
        for kp in ks.get('keypoints',[]):
            m=fk[kp['bone']]
            off=np.array(list(kp.get('offset',[0,0,0]))+[1.0])
            result[(ks.get('layout'),kp.get('index'),kp.get('name'))]=(m@off)[:3]
    return result
