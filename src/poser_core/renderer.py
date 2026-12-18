"""Deterministic NumPy CPU reference rasterizer for MVP conditioning passes."""
from __future__ import annotations
import math
from dataclasses import dataclass
import numpy as np
from .projection import camera_world, world_to_camera
from .passes import srgb_encode, quantize_u8, encode_depth, encode_normals01
from .coordinates import quat_to_mat

@dataclass
class RenderResult:
    rgb: np.ndarray
    depth: np.ndarray
    camera_normals: np.ndarray
    world_normals: np.ndarray
    instance_ids: np.ndarray
    depth_metric: np.ndarray

def skin_mesh(mesh,bone_world_list):
    pos=np.asarray(mesh.positions,float); norm=np.asarray(mesh.normals,float)
    if mesh.joints is None or mesh.weights is None or mesh.inverse_bind is None:
        return pos,norm
    out=np.zeros_like(pos); nout=np.zeros_like(norm)
    ib=np.asarray(mesh.inverse_bind,float)
    for i in range(len(pos)):
        acc=np.zeros((4,4)); nacc=np.zeros(3)
        for j,w in zip(mesh.joints[i],mesh.weights[i]):
            if w==0 or j<0 or j>=len(bone_world_list): continue
            m=np.asarray(bone_world_list[j],float)@ib[int(j)]
            acc += float(w)*m
            r=m[:3,:3]
            nacc += float(w)*(r@norm[i])
        hp=acc@np.array([*pos[i],1.0]); out[i]=hp[:3]
        ln=np.linalg.norm(nacc); nout[i]=nacc/ln if ln else norm[i]
    return out,nout

def render_mesh_instances(instances,camera,width,height,lights=(),ambient=(0.03,0.03,0.03)):
    """Rasterize instances: (positions,normals,triangles,base_color,instance_id)."""
    cw=camera_world(camera); view=world_to_camera(camera); camrot=view[:3,:3]
    zbuf=np.full((height,width),np.inf); ids=np.zeros((height,width),np.uint32)
    wrld=np.zeros((height,width,3)); depth=np.full((height,width),np.inf)
    color=np.zeros((height,width,3))
    for pos,norm,tri,base,iid in instances:
        hp=np.c_[pos,np.ones(len(pos))]; pc=(view@hp.T).T[:,:3]
        # project using same pinhole model; orthographic renderer is not yet supported
        pr=camera['projection']
        if pr['type']!='perspective': raise ValueError('CPU renderer MVP supports perspective cameras only')
        f=1/math.tan(math.radians(pr['fov_y_degrees'])/2); aspect=width/height
        d=-pc[:,2]; valid=d>1e-9
        xn=f*pc[:,0]/(aspect*np.maximum(d,1e-9)); yn=f*pc[:,1]/np.maximum(d,1e-9)
        px=(xn+1)*.5*width; py=(1-yn)*.5*height
        for abc in np.asarray(tri):
            ia,ib,ic=map(int,abc)
            if not (valid[ia] and valid[ib] and valid[ic]): continue
            xs=np.array([px[ia],px[ib],px[ic]]); ys=np.array([py[ia],py[ib],py[ic]])
            minx=max(0,int(math.floor(xs.min()))); maxx=min(width-1,int(math.ceil(xs.max())))
            miny=max(0,int(math.floor(ys.min()))); maxy=min(height-1,int(math.ceil(ys.max())))
            if minx>maxx or miny>maxy: continue
            den=(ys[1]-ys[2])*(xs[0]-xs[2])+(xs[2]-xs[1])*(ys[0]-ys[2])
            if abs(den)<1e-12: continue
            zval=pc[[ia,ib,ic],2]
            for yy in range(miny,maxy+1):
                for xx in range(minx,maxx+1):
                    # pixel centers
                    X=xx+0.5; Y=yy+0.5
                    w0=((ys[1]-ys[2])*(X-xs[2])+(xs[2]-xs[1])*(Y-ys[2]))/den
                    w1=((ys[2]-ys[0])*(X-xs[2])+(xs[0]-xs[2])*(Y-ys[2]))/den
                    w2=1-w0-w1
                    if min(w0,w1,w2)<-1e-9: continue
                    invz=w0/zval[0]+w1/zval[1]+w2/zval[2]
                    if invz==0: continue
                    z=1/invz; dep=-z
                    if dep<=0 or dep>=zbuf[yy,xx]: continue
                    n=w0*norm[ia]+w1*norm[ib]+w2*norm[ic]; nl=np.linalg.norm(n)
                    if nl==0: continue
                    n=n/nl
                    # double-sided: face normal toward camera
                    nc=camrot@n
                    if nc[2]<0: n=-n; nc=-nc
                    shade=np.array(ambient,float)+shade_lights(n,pos[ia]*w0+pos[ib]*w1+pos[ic]*w2,lights)
                    rgb=np.asarray(base[:3])*np.clip(shade,0,1)
                    zbuf[yy,xx]=dep; depth[yy,xx]=dep; ids[yy,xx]=iid; wrld[yy,xx]=n; color[yy,xx]=rgb
    flat=wrld.reshape(-1,3)
    camn=(camrot@flat.T).T.reshape(height,width,3)
    return RenderResult(quantize_u8(srgb_encode(color)),encode_depth(depth,camera['projection']['near'],camera['projection']['far'],16),quantize_u8(encode_normals01(camn)),quantize_u8(encode_normals01(wrld)),ids,depth)

def shade_lights(n,p,lights):
    out=np.zeros(3)
    for l in lights:
        if not l.get('enabled',True): continue
        col=np.asarray(l.get('color',[1,1,1]))*float(l.get('intensity',1))
        if l.get('type')=='directional':
            rot=l.get('transform',{}).get('rotation',[0,0,0,1])
            direction=quat_to_mat(rot)@np.array([0.,0.,-1.])
            out += col*max(0.,float(np.dot(n,-direction)))
        elif l.get('type')=='point':
            lp=np.asarray(l.get('transform',{}).get('translation',[0,0,0]))
            v=lp-np.asarray(p); dist=np.linalg.norm(v)
            if dist>0: out += col*max(0.,float(np.dot(n,v/dist)))/(dist*dist)
    return out
