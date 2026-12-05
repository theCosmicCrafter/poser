"""Structural and semantic validation for canonical scene manifests."""
from __future__ import annotations
import json, math
from dataclasses import dataclass
from pathlib import Path
import jsonschema

@dataclass(frozen=True)
class ValidationError:
    path: str
    message: str
    layer: str = 'semantic'

    def __str__(self): return f'{self.layer}:{self.path}: {self.message}'

_SCHEMA = None

def load_schema(path=None):
    global _SCHEMA
    if path is not None: return json.loads(Path(path).read_text(encoding='utf-8'))
    if _SCHEMA is None:
        _SCHEMA=json.loads((Path(__file__).parents[2]/'schemas/scene.schema.json').read_text(encoding='utf-8'))
    return _SCHEMA

def structural_errors(scene, schema=None):
    schema=schema or load_schema()
    vals=jsonschema.Draft202012Validator(schema)
    return [ValidationError('/'+ '/'.join(map(str,e.absolute_path)), e.message, 'structural') for e in vals.iter_errors(scene)]

def _walk(x, path='$'):
    yield path,x
    if isinstance(x,dict):
        for k,v in x.items(): yield from _walk(v,f'{path}.{k}')
    elif isinstance(x,list):
        for i,v in enumerate(x): yield from _walk(v,f'{path}[{i}]')

def _ids(items): return {x.get('id') for x in items if isinstance(x,dict)}

def semantic_errors(scene):
    errs=[]
    def err(p,m): errs.append(ValidationError(p,m))
    for p,x in _walk(scene):
        if isinstance(x,float) and not math.isfinite(x): err(p,'non-finite number')
    # quaternion norm checks at exact transform/rotation locations
    for p,x in _walk(scene):
        if isinstance(x,list) and len(x)==4 and all(isinstance(v,(int,float)) for v in x) and p.endswith('rotation'):
            n=sum(float(v)*float(v) for v in x)**0.5
            if abs(n-1)>1e-5: err(p,f'quaternion norm {n:.8g} differs from 1')
            w=float(x[3]); lead=next((float(v) for v in x[:3] if abs(float(v))>1e-12),1.0)
            if w < -1e-12 or (abs(w)<=1e-12 and lead<0): err(p,'quaternion sign is not canonical')
    entities=(scene.get('entities') or {})
    actors=entities.get('actors',[]); props=entities.get('props',[])
    cams=scene.get('cameras',[]); lights=scene.get('lights',[]); skels=scene.get('skeletons',[]); assets=scene.get('assets',[])
    groups={'actor':actors,'prop':props,'camera':cams,'light':lights,'skeleton':skels,'asset':assets}
    allids={}
    for kind,items in groups.items():
        seen=set()
        for i,it in enumerate(items):
            idv=it.get('id')
            if idv in seen: err(f'$.{kind}[{i}].id',f'duplicate {kind} id {idv}')
            seen.add(idv)
            if idv in allids: err(f'$.{kind}[{i}].id',f'id {idv} duplicates {allids[idv]}')
            allids[idv]=kind
    inst=[]
    for it in actors+props+cams:
        if 'instance_id' in it: inst.append((it['instance_id'],it.get('id')))
    if len({x[0] for x in inst}) != len(inst): err('$.entities','instance_id values are not unique')
    if any(x[0]==0 for x in inst): err('$.entities','instance_id zero is reserved for background')
    asset_ids=_ids(assets); skel_ids=_ids(skels); cam_ids=_ids(cams)
    for coll,label in ((actors,'actors'),(props,'props')):
        for i,a in enumerate(coll):
            if a.get('asset_ref') not in asset_ids: err(f'$.entities.{label}[{i}].asset_ref','unresolved asset_ref')
            if 'skeleton_ref' in a and a.get('skeleton_ref') not in skel_ids: err(f'$.entities.{label}[{i}].skeleton_ref','unresolved skeleton_ref')
    skelmap={s['id']:s for s in skels if 'id' in s}
    for si,s in enumerate(skels):
        bones={b.get('name'):b for b in s.get('bones',[])}
        roots=0; visiting=set()
        for bi,b in enumerate(s.get('bones',[])):
            par=b.get('parent')
            if par is None: roots+=1
            elif par not in bones: err(f'$.skeletons[{si}].bones[{bi}].parent','unresolved parent bone')
            # cycle detection by parent chase
            seen=set(); cur=b.get('name')
            while cur is not None and cur in bones and cur not in seen:
                seen.add(cur); cur=bones[cur].get('parent')
            if cur is not None and cur in seen: err(f'$.skeletons[{si}].bones[{bi}]','bone parent cycle')
        if roots != 1: err(f'$.skeletons[{si}].bones',f'expected exactly one root, got {roots}')
        for ks_i,ks in enumerate(s.get('keypoint_sets',[])):
            inds=[]
            max_index={'openpose_18':17,'dwpose_134':133}.get(ks.get('layout'))
            for ki,k in enumerate(ks.get('keypoints',[])):
                inds.append(k.get('index'))
                if k.get('bone') not in bones: err(f'$.skeletons[{si}].keypoint_sets[{ks_i}].keypoints[{ki}].bone','unresolved anchor bone')
                if max_index is not None and isinstance(k.get('index'),int) and k['index']>max_index: err(f'$.skeletons[{si}].keypoint_sets[{ks_i}].keypoints[{ki}].index','index outside layout bounds')
            if len(inds)!=len(set(inds)): err(f'$.skeletons[{si}].keypoint_sets[{ks_i}]','duplicate keypoint indexes')
    for ai,a in enumerate(actors):
        sk=skelmap.get(a.get('skeleton_ref'))
        if sk:
            names={b.get('name') for b in sk.get('bones',[])}
            for bn in (a.get('pose') or {}).get('bones',{}):
                if bn not in names: err(f'$.entities.actors[{ai}].pose.bones.{bn}','pose bone missing from skeleton')
    for ci,c in enumerate(cams):
        pr=c.get('projection') or {}
        if pr.get('far',1) <= pr.get('near',0): err(f'$.cameras[{ci}].projection.far','far must be greater than near')
    if scene.get('active_camera') and scene.get('active_camera') not in cam_ids: err('$.active_camera','unresolved active camera')
    for pi,p in enumerate(scene.get('render_passes',[])):
        if p.get('camera_ref') not in cam_ids: err(f'$.render_passes[{pi}].camera_ref','unresolved camera_ref')
        r=p.get('resolution') or {}
        if r.get('width',1)<0 or r.get('height',1)<0: err(f'$.render_passes[{pi}].resolution','negative resolution override')
        out=p.get('output') or {}; fmt=out.get('format'); bd=out.get('bit_depth')
        if fmt=='png' and bd not in (8,16): err(f'$.render_passes[{pi}].output.bit_depth','png requires 8/16-bit')
        if fmt=='exr' and bd not in (16,32): err(f'$.render_passes[{pi}].output.bit_depth','exr requires 16/32-bit')
        if fmt=='json' and bd is not None: err(f'$.render_passes[{pi}].output.bit_depth','json output must not declare raster bit depth')
    allowed={'CC0-1.0','MIT','Apache-2.0','0BSD','BSD-2-Clause','BSD-3-Clause'}
    for ai,a in enumerate(assets):
        if a.get('license',{}).get('spdx') not in allowed: err(f'$.assets[{ai}].license.spdx','asset license is not bundle-compatible')
    return errs

def validate_scene(scene, schema=None):
    errs=structural_errors(scene,schema)
    if not errs: errs.extend(semantic_errors(scene))
    return errs

def validate_scene_or_raise(scene, schema=None):
    errs=validate_scene(scene,schema)
    if errs: raise ValueError('; '.join(map(str,errs)))
    return scene
