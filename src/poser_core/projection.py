"""Camera transforms and canonical pixel projection."""
from __future__ import annotations
import math, numpy as np
from .coordinates import trs_matrix, invert_trs, quat_to_mat, mat_to_quat

def look_at_matrix(position,target,up=(0,1,0)):
    pos=np.asarray(position,float); tgt=np.asarray(target,float)
    fwd=tgt-pos; fwd=fwd/np.linalg.norm(fwd)
    up=np.asarray(up,float); right=np.cross(fwd,up); right=right/np.linalg.norm(right)
    trueup=np.cross(right,fwd)
    back=-fwd
    m=np.eye(4); m[:3,0]=right; m[:3,1]=trueup; m[:3,2]=back; m[:3,3]=pos
    return m

def camera_world(camera):
    if camera.get('look_at'):
        la=camera['look_at']; return look_at_matrix(camera['transform']['translation'],la['target'],la.get('up',[0,1,0]))
    t=camera['transform']; return trs_matrix(t['translation'],t['rotation'],t.get('scale',[1,1,1]))

def world_to_camera(camera):
    return invert_trs(camera_world(camera))

def project_point(camera,point,width,height):
    pc=world_to_camera(camera)@np.array([*point,1.0]); x,y,z=pc[:3]; d=-z
    pr=camera['projection']; aspect=width/height
    if d<=0: return np.array([np.nan,np.nan]),d
    if pr['type']=='perspective':
        f=1/math.tan(math.radians(pr['fov_y_degrees'])/2)
        xn=f*x/(aspect*d); yn=f*y/d
    elif pr['type']=='orthographic':
        h=pr.get('ortho_height',pr.get('height',2.0)); w=h*aspect
        xn=x/(w/2); yn=y/(h/2)
    else: raise ValueError('unsupported projection type')
    return np.array([(xn+1)*.5*width,(1-yn)*.5*height]),d
