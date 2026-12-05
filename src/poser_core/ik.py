"""Deterministic analytic two-bone IK for MVP limb chains."""
from __future__ import annotations
import math, numpy as np
from .coordinates import quat_mul, quat_to_mat, mat_to_quat, invert_trs, canonical_quat
from .skeleton import forward_kinematics, bone_map

MVP_CHAINS={
 'left_arm':('leftUpperArm','leftLowerArm','leftHand'),
 'right_arm':('rightUpperArm','rightLowerArm','rightHand'),
 'left_leg':('leftUpperLeg','leftLowerLeg','leftFoot'),
 'right_leg':('rightUpperLeg','rightLowerLeg','rightFoot'),
}

def quat_axis_angle(axis,angle):
    axis=np.asarray(axis,float); n=np.linalg.norm(axis)
    if n<1e-12 or abs(angle)<1e-14: return np.array([0.,0.,0.,1.])
    axis/=n; s=math.sin(angle/2); return np.array([axis[0]*s,axis[1]*s,axis[2]*s,math.cos(angle/2)])

def rotation_between(a,b):
    a=np.asarray(a,float); b=np.asarray(b,float)
    a=a/np.linalg.norm(a); b=b/np.linalg.norm(b)
    c=np.cross(a,b); d=float(np.dot(a,b)); sn=np.linalg.norm(c)
    if sn<1e-12:
        if d>0: return np.array([0.,0.,0.,1.])
        # 180 degrees: pick a stable perpendicular axis
        axis=np.cross(a,np.array([1.,0.,0.]))
        if np.linalg.norm(axis)<1e-8: axis=np.cross(a,np.array([0.,1.,0.]))
        return quat_axis_angle(axis,math.pi)
    return quat_axis_angle(c/sn,math.atan2(sn,d))

def role_to_bone(skeleton,role):
    for b in skeleton.get('bones',[]):
        if b.get('humanoid_role')==role: return b['name']
    raise KeyError(f'skeleton lacks humanoid role {role}')

def solve_two_bone_ik(skeleton,pose,actor_transform,chain,target,pole=None,twist=0.0):
    """Solve MVP chain and return {bone_name: quaternion local rotations}.

    Inputs are canonical world-space. Bone lengths are fixed from current/rest skeleton;
    unreachable targets are clamped to reach. End bone local rotation is unchanged.
    """
    roles=MVP_CHAINS[chain]; names=[role_to_bone(skeleton,r) for r in roles]
    rootn,midn,endn=names
    fk=forward_kinematics(skeleton,pose,actor_transform)
    A=fk[rootn][:3,3]; B=fk[midn][:3,3]; C=fk[endn][:3,3]
    T=np.asarray(target,float).copy()
    l1=float(np.linalg.norm(B-A)); l2=float(np.linalg.norm(C-B))
    total=l1+l2
    toT=T-A; dist=float(np.linalg.norm(toT))
    if dist<1e-12: raise ValueError('IK target coincides with chain root')
    if dist>total: T=A+toT/dist*(total-1e-9); dist=total-1e-9
    elif dist<abs(l1-l2)+1e-9: T=A+toT/dist*(abs(l1-l2)+1e-9); dist=abs(l1-l2)+1e-9
    d=(T-A)/dist
    cur_n=np.cross(B-A,C-B)
    if pole is not None: cur_n=np.cross(np.asarray(pole,float)-A,d)
    if np.linalg.norm(cur_n)<1e-10:
        tmp=np.array([1.,0.,0.]) if abs(d[0])<.9 else np.array([0.,1.,0.])
        cur_n=np.cross(d,tmp)
    n=cur_n/np.linalg.norm(cur_n)
    # Law of cosines at root; choose side consistent with current/pole normal.
    cosA=max(-1.,min(1.,(l1*l1+dist*dist-l2*l2)/(2*l1*dist)))
    sinA=math.sqrt(max(0.,1-cosA*cosA))
    e=np.cross(n,d); e=e/np.linalg.norm(e)
    # Prefer branch closest to current mid.
    cand=[]
    for sign in (1.,-1.): cand.append(A+d*(l1*cosA)+e*(sign*l1*sinA))
    Bp=min(cand,key=lambda x:float(np.dot(x-B,x-B)))
    q1=rotation_between(B-A,Bp-A)
    # Approximate lower limb after rotating upper chain as a rigid body.
    v2=q1_apply(q1,C-B)
    q2=rotation_between(v2,T-Bp)
    if twist:
        axis=(T-Bp)/max(float(np.linalg.norm(T-Bp)),1e-12)
        q2=quat_mul(quat_axis_angle(axis,float(twist)),q2)
    Rw1=fk[rootn][:3,:3]; Rw2=fk[midn][:3,:3]
    # These matrices include scale. MVP expects unit scale; normalize rotation extraction.
    q1w=quat_mul(q1,mat_to_quat(Rw1/np.linalg.norm(Rw1[:,0])))
    q2w=quat_mul(quat_mul(q2,q1),mat_to_quat(Rw2/np.linalg.norm(Rw2[:,0])))
    # Convert desired world rotations to local rotations under posed parents.
    root_parent=np.array([0.,0.,0.,1.])
    # parent of root chain is walked with original pose; sufficient for MVP limbs whose chains start at body limbs.
    parent_world=fk.get(bone_map(skeleton)[rootn].get('parent'))
    if parent_world is not None:
        parent_rot=mat_to_quat(parent_world[:3,:3]/np.linalg.norm(parent_world[:3,0]))
        q1local=quat_mul(quat_inv(parent_rot),q1w)
    else: q1local=q1w
    q2local=quat_mul(quat_inv(q1w),q2w)
    q1local=canonical_quat(q1local); q2local=canonical_quat(q2local)
    return {rootn:{'rotation':[float(x) for x in q1local]},midn:{'rotation':[float(x) for x in q2local]}}

def q1_apply(q,v):
    return quat_to_mat(q)@np.asarray(v,float)

def quat_inv(q):
    q=np.asarray(q,float); return np.array([-q[0],-q[1],-q[2],q[3]])
