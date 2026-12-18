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
def normal_transform(m):
    r=np.asarray(m,dtype=float)[:3,:3]
    if abs(np.linalg.det(r))>1e-12: return np.linalg.inv(r).T
    return np.linalg.pinv(r).T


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
            nacc += float(w)*(normal_transform(m)@norm[i])
        hp=acc@np.array([*pos[i],1.0]); out[i]=hp[:3]
        ln=np.linalg.norm(nacc); nout[i]=nacc/ln if ln else norm[i]
    return out,nout

def _clip_near(pc,pos,norm,near):
    verts=list(zip(pc,pos,norm)); out=[]
    def inside(v): return -v[0][2]>=near
    for i,cur in enumerate(verts):
        prev=verts[i-1]
        ci,pi=inside(cur),inside(prev)
        if ci!=pi:
            d0=-prev[0][2]; d1=-cur[0][2]; t=(near-d0)/(d1-d0)
            out.append(tuple(a+(b-a)*t for a,b in zip(prev,cur)))
        if ci: out.append(cur)
    return out

def _rasterize_once(instances,camera,width,height,lights,ambient,background):
    view=world_to_camera(camera); camrot=view[:3,:3]
    zbuf=np.full((height,width),np.inf); ids=np.zeros((height,width),np.uint32)
    wrld=np.zeros((height,width,3)); depth=np.full((height,width),np.inf)
    color=np.zeros((height,width,3)); color[:]=np.asarray(background,float)
    pr=camera['projection']; aspect=width/height
    perspective=pr['type']=='perspective'
    if perspective: f=1/math.tan(math.radians(pr['fov_y_degrees'])/2)
    elif pr['type']!='orthographic': raise ValueError('unsupported projection type')
    near=float(pr['near'])
    def emit(verts):
        pc=np.array([v[0] for v in verts]); wpos=np.array([v[1] for v in verts]); wnrm=np.array([v[2] for v in verts])
        d=-pc[:,2]
        if perspective:
            xn=f*pc[:,0]/(aspect*d); yn=f*pc[:,1]/d
        else:
            oh=pr.get('ortho_height',pr.get('height',2.0)); ow=oh*aspect
            xn=pc[:,0]/(ow/2); yn=pc[:,1]/(oh/2)
        px=(xn+1)*.5*width; py=(1-yn)*.5*height
        xs=px; ys=py
        minx=max(0,int(math.floor(xs.min()))); maxx=min(width-1,int(math.ceil(xs.max())))
        miny=max(0,int(math.floor(ys.min()))); maxy=min(height-1,int(math.ceil(ys.max())))
        if minx>maxx or miny>maxy: return
        den=(ys[1]-ys[2])*(xs[0]-xs[2])+(xs[2]-xs[1])*(ys[0]-ys[2])
        if abs(den)<1e-12: return
        zval=pc[:,2]
        Yg,Xg=np.mgrid[miny:maxy+1,minx:maxx+1]
        X=Xg.astype(float)+0.5; Y=Yg.astype(float)+0.5
        w0=((ys[1]-ys[2])*(X-xs[2])+(xs[2]-xs[1])*(Y-ys[2]))/den
        w1=((ys[2]-ys[0])*(X-xs[2])+(xs[0]-xs[2])*(Y-ys[2]))/den
        w2=1-w0-w1
        inside=(w0>=-1e-9)&(w1>=-1e-9)&(w2>=-1e-9)
        if perspective:
            invz=w0/zval[0]+w1/zval[1]+w2/zval[2]
            valid=inside&(invz!=0)
            z=np.zeros_like(invz); np.divide(1.0,invz,out=z,where=valid); dep=-z
            n=(w0[...,None]*wnrm[0]/zval[0]+w1[...,None]*wnrm[1]/zval[1]+w2[...,None]*wnrm[2]/zval[2])*z[...,None]
            pnt=(w0[...,None]*wpos[0]/zval[0]+w1[...,None]*wpos[1]/zval[1]+w2[...,None]*wpos[2]/zval[2])*z[...,None]
        else:
            z=w0*zval[0]+w1*zval[1]+w2*zval[2]; dep=-z
            valid=inside.copy()
            n=w0[...,None]*wnrm[0]+w1[...,None]*wnrm[1]+w2[...,None]*wnrm[2]
            pnt=w0[...,None]*wpos[0]+w1[...,None]*wpos[1]+w2[...,None]*wpos[2]
        zsub=zbuf[miny:maxy+1,minx:maxx+1]
        valid &= (dep>=near)&(dep>0)&(dep<zsub)
        nl=np.linalg.norm(n,axis=2); valid &= nl>0
        if not valid.any(): return
        n[valid]=n[valid]/nl[valid,None]
        nc=n@camrot.T
        flip=(nc[:,:,2]<0)&valid
        n[flip]*=-1
        idx=np.flatnonzero(valid.ravel())
        flatn=n.reshape(-1,3)[idx]; flatp=pnt.reshape(-1,3)[idx]
        shade=np.asarray(ambient,float)+shade_lights_array(flatn,flatp,lights)
        rgb=np.asarray(emit.base[:3])*np.clip(shade,0,1)
        dsub=depth[miny:maxy+1,minx:maxx+1]; isub=ids[miny:maxy+1,minx:maxx+1]
        wsub=wrld[miny:maxy+1,minx:maxx+1]; csub=color[miny:maxy+1,minx:maxx+1]
        zsub[valid]=dep[valid]; dsub[valid]=dep[valid]; isub[valid]=emit.iid; wsub[valid]=n[valid]; csub[valid]=rgb
    for pos,norm,tri,base,iid in instances:
        hp=np.c_[pos,np.ones(len(pos))]; allpc=(view@hp.T).T[:,:3]
        emit.base=base; emit.iid=iid
        for abc in np.asarray(tri):
            ia,ib,ic=map(int,abc)
            verts=[(allpc[ia],pos[ia],norm[ia]),(allpc[ib],pos[ib],norm[ib]),(allpc[ic],pos[ic],norm[ic])]
            clipped=_clip_near(pc=np.array([v[0] for v in verts]),pos=np.array([v[1] for v in verts]),norm=np.array([v[2] for v in verts]),near=near)
            if len(clipped)<3: continue
            for k in range(1,len(clipped)-1): emit([clipped[0],clipped[k],clipped[k+1]])
    flat=wrld.reshape(-1,3); camn=(camrot@flat.T).T.reshape(height,width,3)
    return {'linear_rgb':color,'depth':depth,'ids':ids,'world_normals':wrld,'camera_normals':camn}

def render_mesh_instances(instances,camera,width,height,lights=(),ambient=(0.03,0.03,0.03),background=(0,0,0)):
    """Rasterize instances: (positions,normals,triangles,base_color,instance_id).

    Data passes are single-sample; RGB is fixed 2x2 box-filter supersampling per RFC.
    """
    data=_rasterize_once(instances,camera,width,height,lights,ambient,background)
    hi=_rasterize_once(instances,camera,width*2,height*2,lights,ambient,background)
    rgb_linear=hi['linear_rgb'].reshape(height,2,width,2,3).mean(axis=(1,3))
    valid=np.isfinite(data['depth'])
    cn=quantize_u8(encode_normals01(data['camera_normals'])); wn=quantize_u8(encode_normals01(data['world_normals']))
    cn[~valid]=0; wn[~valid]=0
    return RenderResult(quantize_u8(srgb_encode(rgb_linear)),encode_depth(data['depth'],camera['projection']['near'],camera['projection']['far'],16),cn,wn,data['ids'],data['depth'])

def shade_lights_array(normals,points,lights):
    out=np.zeros((len(normals),3))
    for l in lights:
        if not l.get('enabled',True): continue
        col=np.asarray(l.get('color',[1,1,1]))*float(l.get('intensity',1))
        typ=l.get('type')
        if typ=='directional':
            rot=l.get('transform',{}).get('rotation',[0,0,0,1])
            direction=quat_to_mat(rot)@np.array([0.,0.,-1.])
            nd=np.maximum(0.,normals@(-direction))
            out += nd[:,None]*col
        elif typ=='point':
            lp=np.asarray(l.get('transform',{}).get('translation',[0,0,0]))
            v=lp[None,:]-points; dist=np.linalg.norm(v,axis=1)
            ok=dist>0
            nd=np.zeros(len(points)); nd[ok]=np.maximum(0.,np.sum(normals[ok]*(v[ok]/dist[ok,None]),axis=1))/(dist[ok]*dist[ok])
            out += nd[:,None]*col
        elif typ not in ('directional','point'):
            raise ValueError(f'unsupported enabled light type for CPU MVP renderer: {typ}')
    return out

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
        elif l.get('type') not in ('directional','point'):
            raise ValueError(f"unsupported enabled light type for CPU MVP renderer: {l.get('type')}")
    return out
