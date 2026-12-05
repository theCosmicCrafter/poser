"""Canonical coordinate conversion and quaternion helpers.

Canonical space: right-handed, Y-up, metres. Quaternion order is xyzw.
Matrices are row-major numpy arrays for computation and compose with column vectors.
"""
from __future__ import annotations
import numpy as np

# Orientation-only basis changes, dst <- src.
M_B_C = np.array([[1.,0.,0.],[0.,0.,-1.],[0.,1.,0.]])
M_C_B = M_B_C.T
M_U_C = np.array([[0.,0.,1.],[-1.,0.,0.],[0.,1.,0.]])
M_C_U = M_U_C.T


def v3(v): return np.asarray(v, dtype=np.float64).reshape(3)

def normalize_quat(q):
    q=np.asarray(q,dtype=np.float64).reshape(4)
    n=np.linalg.norm(q)
    if not np.isfinite(n) or n == 0: raise ValueError('invalid zero/non-finite quaternion')
    return q/n


def canonical_quat(q, eps=1e-12):
    q=normalize_quat(q)
    if q[3] < -eps or (abs(q[3]) <= eps and next((x for x in q[:3] if abs(x)>eps),1.0) < 0):
        q=-q
    return q


def quat_mul(a,b):
    ax,ay,az,aw=normalize_quat(a); bx,by,bz,bw=normalize_quat(b)
    return np.array([aw*bx+ax*bw+ay*bz-az*by,
                     aw*by-ax*bz+ay*bw+az*bx,
                     aw*bz+ax*by-ay*bx+az*bw,
                     aw*bw-ax*bx-ay*by-az*bz])


def quat_to_mat(q):
    x,y,z,w=normalize_quat(q)
    return np.array([
        [1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
        [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
        [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]],dtype=np.float64)


def mat_to_quat(m):
    m=np.asarray(m,dtype=np.float64).reshape(3,3)
    t=np.trace(m)
    if t>0:
        s=np.sqrt(t+1)*2; w=s/4; x=(m[2,1]-m[1,2])/s; y=(m[0,2]-m[2,0])/s; z=(m[1,0]-m[0,1])/s
    else:
        i=int(np.argmax(np.diag(m))); j=(i+1)%3; k=(i+2)%3
        s=np.sqrt(max(0.,1+m[i,i]-m[j,j]-m[k,k]))*2
        q=np.empty(4); q[3]=(m[k,j]-m[j,k])/s; q[i]=s/4; q[j]=(m[j,i]+m[i,j])/s; q[k]=(m[k,i]+m[i,k])/s
        x,y,z,w=q
    return canonical_quat(np.array([x,y,z,w]))


def trs_matrix(translation, rotation, scale=(1,1,1)):
    out=np.eye(4); out[:3,:3]=quat_to_mat(rotation)@np.diag(v3(scale)); out[:3,3]=v3(translation); return out


def invert_trs(m):
    m=np.asarray(m,dtype=np.float64).reshape(4,4); r=m[:3,:3]; t=m[:3,3]
    ri=np.linalg.inv(r); out=np.eye(4); out[:3,:3]=ri; out[:3,3]=-ri@t; return out


def convert_rotation_matrix(r, basis):
    r=np.asarray(r,dtype=np.float64).reshape(3,3); return basis@r@basis.T


def canonical_to_blender_vec(v): return M_B_C@v3(v)
def blender_to_canonical_vec(v): return M_C_B@v3(v)
def canonical_to_unreal_vec(v): return 100.0*(M_U_C@v3(v))
def unreal_to_canonical_vec(v): return M_C_U@(v3(v)/100.0)

def canonical_to_blender_quat(q): return canonical_quat(mat_to_quat(convert_rotation_matrix(quat_to_mat(q),M_B_C)))
def blender_to_canonical_quat(q): return canonical_quat(mat_to_quat(convert_rotation_matrix(quat_to_mat(q),M_C_B)))
def canonical_to_unreal_quat(q): return canonical_quat(mat_to_quat(convert_rotation_matrix(quat_to_mat(q),M_U_C)))
def unreal_to_canonical_quat(q): return canonical_quat(mat_to_quat(convert_rotation_matrix(quat_to_mat(q),M_C_U)))

def convert_rigid_transform(translation,rotation,pos_fn,rot_fn):
    """Convert translation xyz + xyzw quaternion for a rigid transform."""
    return pos_fn(translation).tolist(),rot_fn(rotation).tolist()

def canonical_to_blender_transform(t,q): return convert_rigid_transform(t,q,canonical_to_blender_vec,canonical_to_blender_quat)
def blender_to_canonical_transform(t,q): return convert_rigid_transform(t,q,blender_to_canonical_vec,blender_to_canonical_quat)
def canonical_to_unreal_transform(t,q): return convert_rigid_transform(t,q,canonical_to_unreal_vec,canonical_to_unreal_quat)
def unreal_to_canonical_transform(t,q): return convert_rigid_transform(t,q,unreal_to_canonical_vec,unreal_to_canonical_quat)
