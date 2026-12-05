"""Minimal glTF 2.0 binary loader for the documented MVP mesh subset.

Supported: one or more TRIANGLES primitives with POSITION, NORMAL, optional
JOINTS_0/WEIGHTS_0, optional unsigned indices, baseColorFactor, and skin inverse
bind matrices. Unsupported features raise ValueError rather than being guessed.
"""
from __future__ import annotations
import json, struct
from dataclasses import dataclass
import numpy as np

CT={5120:('b',1),5121:('B',1),5122:('h',2),5123:('H',2),5125:('I',4),5126:('f',4)}
NCOMP={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}

@dataclass
class MeshData:
    positions: np.ndarray
    normals: np.ndarray
    triangles: np.ndarray
    joints: np.ndarray|None=None
    weights: np.ndarray|None=None
    inverse_bind: np.ndarray|None=None
    base_color: tuple=(0.8,0.8,0.8)
    joint_names: list|None=None

def load_glb(path):
    data=open(path,'rb').read()
    if data[:4]!=b'glTF': raise ValueError('not a GLB file')
    version,length=struct.unpack_from('<II',data,4)
    if version!=2: raise ValueError('unsupported GLB version')
    off=12; js=None; binbuf=b''
    while off<length:
        clen,ctype=struct.unpack_from('<II',data,off); off+=8
        chunk=data[off:off+clen]; off+=clen
        if ctype==0x4E4F534A: js=json.loads(chunk.decode('utf-8'))
        elif ctype==0x004E4942: binbuf=chunk
    if js is None: raise ValueError('GLB missing JSON chunk')
    def accessor(idx):
        a=js['accessors'][idx]; bv=js['bufferViews'][a['bufferView']]
        if 'byteStride' in bv and bv['byteStride'] not in (None,0): raise ValueError('strided accessors unsupported')
        fmt,size=CT[a['componentType']]; n=NCOMP[a['type']]
        start=bv.get('byteOffset',0)+a.get('byteOffset',0); count=a['count']
        arr=np.frombuffer(binbuf,dtype=np.dtype(fmt),count=count*n,offset=start).reshape(count,n)
        if a.get('normalized'): raise ValueError('normalized accessors unsupported')
        return arr.copy()
    meshes=[]
    inverse_bind=None
    joint_names=None
    if js.get('skins'):
        skin=js['skins'][0]
        if 'inverseBindMatrices' in skin:
            inverse_bind=accessor(skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1)
        joint_names=[js.get('nodes',[])[j].get('name',str(j)) for j in skin.get('joints',[])] or None
    for mesh in js.get('meshes',[]):
        for prim in mesh.get('primitives',[]):
            if prim.get('mode',4)!=4: raise ValueError('only TRIANGLES primitives supported')
            attrs=prim['attributes']; pos=accessor(attrs['POSITION']).astype(np.float64)
            norm=accessor(attrs['NORMAL']).astype(np.float64) if 'NORMAL' in attrs else np.zeros_like(pos)
            if 'indices' in prim: tri=accessor(prim['indices']).astype(np.int32).reshape(-1,3)
            else: tri=np.arange(len(pos),dtype=np.int32).reshape(-1,3)
            joints=accessor(attrs['JOINTS_0']).astype(np.int32) if 'JOINTS_0' in attrs else None
            weights=accessor(attrs['WEIGHTS_0']).astype(np.float64) if 'WEIGHTS_0' in attrs else None
            color=(0.8,0.8,0.8)
            if 'material' in prim:
                mat=js.get('materials',[])[prim['material']]
                color=tuple(mat.get('pbrMetallicRoughness',{}).get('baseColorFactor',[.8,.8,.8,1])[:3])
            meshes.append(MeshData(pos,norm,tri,joints,weights,inverse_bind,color,joint_names))
    return meshes
