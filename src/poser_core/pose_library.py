"""Versioned pose-library import/export."""
import copy, json, math
from .serialization import canonical_json
from .coordinates import canonical_quat

FORMAT='sa3d.pose_library.v1'

def export_pose(scene,actor_id,name=None):
    actor=next(a for a in scene['entities']['actors'] if a['id']==actor_id)
    bones=(actor.get('pose') or {}).get('bones',{})
    return {'format':FORMAT,'name':name or actor.get('name',actor_id),'skeleton_ref':actor.get('skeleton_ref'),'coordinate_system':scene['coordinate_system'],'bones':{bn:{'rotation':list(v['rotation'])} for bn,v in bones.items() if 'rotation' in v}}

def export_pose_json(scene,actor_id,name=None): return canonical_json(export_pose(scene,actor_id,name))

def import_pose(scene,pose_doc,actor_id,strict=True):
    if isinstance(pose_doc,str): pose_doc=json.loads(pose_doc)
    if pose_doc.get('format')!=FORMAT: raise ValueError('unsupported pose library format')
    out=copy.deepcopy(scene); actor=next(a for a in out['entities']['actors'] if a['id']==actor_id)
    sk=next(s for s in out['skeletons'] if s['id']==actor.get('skeleton_ref'))
    valid={b['name'] for b in sk['bones']}; applied=[]; skipped=[]
    actor.setdefault('pose',{}).setdefault('bones',{})
    for bn,v in pose_doc.get('bones',{}).items():
        q=v.get('rotation')
        ok=isinstance(q,list) and len(q)==4 and all(isinstance(x,(int,float)) and math.isfinite(x) for x in q) and abs(sum(x*x for x in q)**.5-1)<=1e-5
        if bn in valid and ok:
            actor['pose']['bones'].setdefault(bn,{})['rotation']=[float(x) for x in canonical_quat(q)]; applied.append(bn)
        else:
            skipped.append(bn)
            if strict: raise ValueError(f'pose bone rejected: {bn}')
    return out,{'applied':applied,'skipped':skipped,'actor_id':actor_id}
