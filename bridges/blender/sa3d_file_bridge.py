"""
SPDX-License-Identifier: GPL-3.0-only
Isolated Blender-hosted SA3D file bridge adapter.

Run inside Blender's Python interpreter, outside the MIT core package:
    blender --background --python bridges/blender/sa3d_file_bridge.py -- /path/to/bridge

This process boundary is intentional: the core never imports bpy. The MVP adapter
mirrors entity/camera/light transforms as Blender empties and preserves the canonical
manifest in a scene custom property for lossless pull. Skinning/mesh reconstruction is
explicitly outside this bridge MVP.
"""
import json, sys, time
from pathlib import Path
import bpy
from mathutils import Matrix, Quaternion

root=Path(sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'sa3d_bridge')
reqdir=root/'requests'; respdir=root/'responses'; reqdir.mkdir(parents=True,exist_ok=True); respdir.mkdir(parents=True,exist_ok=True)
# Canonical right/Y-up metre -> Blender right/Z-up metre.
def cb(v): x,y,z=v; return (x,-z,y)
A=Matrix(((1,0,0),(0,0,-1),(0,1,0)))
def cb_quat(q):
    x,y,z,w=q; r=Quaternion((w,x,y,z)).to_matrix(); return tuple((A@r@A.transposed()).to_quaternion())  # wxyz
def bc_quat(q):
    w,x,y,z=q; r=Quaternion((w,x,y,z)).to_matrix(); out=(A.transposed()@r@A).to_quaternion(); return (out.x,out.y,out.z,out.w)  # xyzw
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def write(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+".tmp")
    tmp.write_text(json.dumps(obj,sort_keys=True,separators=(',',':'))+chr(10),encoding="utf-8")
    tmp.replace(p)
def canonical_scene(): return json.loads(bpy.context.scene.get('sa3d_scene_json','{}'))
def apply_scene(scene):
    bpy.context.scene['sa3d_scene_json']=json.dumps(scene,sort_keys=True,separators=(',',':'))
    coll=bpy.data.collections.get('SA3D') or bpy.data.collections.new('SA3D')
    if coll.name not in bpy.context.scene.collection.children: bpy.context.scene.collection.children.link(coll)
    items=[]
    ent=scene.get('entities',{})
    items += [('actor',x) for x in ent.get('actors',[])]+[('prop',x) for x in ent.get('props',[])]
    items += [('camera',x) for x in scene.get('cameras',[])]+[('light',x) for x in scene.get('lights',[])]
    for kind,x in items:
        name='SA3D.'+kind+'.'+x['id']; obj=bpy.data.objects.get(name) or bpy.data.objects.new(name,None)
        if obj.name not in coll.objects: coll.objects.link(obj)
        tr=x.get('transform',{}); obj.empty_display_size=.1; obj.location=cb(tr.get('translation',[0,0,0])); obj.rotation_mode='QUATERNION'; q=cb_quat(tr.get('rotation',[0,0,0,1])); obj.rotation_quaternion=q; obj.scale=tr.get('scale',[1,1,1])
        obj['sa3d_kind']=kind; obj['sa3d_id']=x['id']
def update_transforms(scene):
    import copy
    out=copy.deepcopy(scene); groups=[('actors',out.get('entities',{}).get('actors',[]),'actor'),('props',out.get('entities',{}).get('props',[]),'prop')]
    for cname,items,kind in groups:
        for x in items:
            obj=bpy.data.objects.get('SA3D.'+kind+'.'+x['id'])
            if obj:
                x['transform']['translation']=[obj.location.x,obj.location.z,-obj.location.y]
                q=obj.rotation_quaternion; x['transform']['rotation']=list(bc_quat((q.w,q.x,q.y,q.z)))
    return out
def handle(method,params,rid):
    if method=='sa3d.capabilities.get': return {'adapter':'blender-file','blender_version':bpy.app.version_string,'methods':['sa3d.capabilities.get','sa3d.scene.push','sa3d.scene.pull','sa3d.scene.ping','sa3d.render.request','sa3d.render.status','sa3d.render.fetch']}
    if method=='sa3d.scene.ping': return {'ok':True}
    if method=='sa3d.scene.push': apply_scene(params['scene']); return {'ok':True}
    if method=='sa3d.scene.pull': return {'scene':update_transforms(canonical_scene())}
    if method=='sa3d.render.request': return {'job_id':'unsupported-in-file-bridge-mvp','status':'unsupported'}
    if method=='sa3d.render.status': return {'status':'unsupported'}
    if method=='sa3d.render.fetch': return {'passes_zip_path':''}
    raise ValueError(method)
print('SA3D Blender file bridge watching',root)
while True:
    for p in sorted(reqdir.glob('*.request.json')):
        req=read(p)
        try: result=handle(req['method'],req.get('params',{}),req['id']); resp={'bridge_version':1,'id':req['id'],'result':result}
        except Exception as e: resp={'bridge_version':1,'id':req['id'],'error':str(e)}
        write(respdir/(req['id']+'.response.json'),resp); p.unlink()
    time.sleep(.05)
