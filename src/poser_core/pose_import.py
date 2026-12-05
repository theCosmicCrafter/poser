"""Weak monocular OpenPose/DWPose ingestion into MVP limb IK targets.

This is intentionally not a neural lifter: it back-projects available wrist/ankle
keypoints at a caller-supplied metric depth hint and solves the MVP limb chains.
Unavailable or zero-confidence keypoints are skipped explicitly.
"""
import copy, json, math
import numpy as np
from .projection import camera_world, project_point
from .ik import solve_two_bone_ik

CHAIN_KEYPOINTS={'right_arm':('right_wrist',4),'left_arm':('left_wrist',7),'right_leg':('right_ankle',10),'left_leg':('left_ankle',13)}

def parse_pose_frames(doc):
    if isinstance(doc,str): doc=json.loads(doc)
    if not isinstance(doc,list) or not doc or 'people' not in doc[0]: raise ValueError('expected OpenPose-style frame list')
    return doc

def backproject_pixel(camera,px,py,width,height,depth):
    pr=camera['projection']; aspect=width/height
    if pr['type']!='perspective': raise ValueError('monocular ingestion MVP supports perspective cameras only')
    f=1/math.tan(math.radians(pr['fov_y_degrees'])/2)
    xn=(px/width)*2-1; yn=1-(py/height)*2
    xv=xn*aspect*depth/f; yv=yn*depth/f; zv=-depth
    return (camera_world(camera)@np.array([xv,yv,zv,1.0]))[:3]

def import_image_pose(scene,pose_doc,actor_id,camera_id=None,depth_hint=4.0,person_index=0,min_score=.5):
    frames=parse_pose_frames(pose_doc); frame=frames[0]
    if person_index<0 or person_index>=len(frame['people']): raise ValueError('person_index out of range')
    person=frame['people'][person_index]
    width=frame.get('canvas_width'); height=frame.get('canvas_height')
    if not width or not height: raise ValueError('pose frame requires canvas_width and canvas_height')
    camid=camera_id or scene.get('active_camera'); camera=next(c for c in scene['cameras'] if c['id']==camid)
    out=copy.deepcopy(scene); ai=next(i for i,a in enumerate(out['entities']['actors']) if a['id']==actor_id); actor=out['entities']['actors'][ai]
    sk=next(s for s in out['skeletons'] if s['id']==actor.get('skeleton_ref'))
    pose=copy.deepcopy(actor.get('pose',{'bones':{}})); applied=[]; skipped=[]
    flat=person.get('pose_keypoints_2d',[])
    for chain,(name,idx) in CHAIN_KEYPOINTS.items():
        if len(flat)<idx*3+3: skipped.append(chain+':missing'); continue
        x,y,score=flat[idx*3:idx*3+3]
        if score<min_score: skipped.append(chain+':zero_confidence'); continue
        target=backproject_pixel(camera,x,y,width,height,depth_hint)
        try:
            sol=solve_two_bone_ik(sk,pose,actor.get('transform'),chain,target)
        except Exception as e:
            skipped.append(chain+':'+type(e).__name__); continue
        for bn,ov in sol.items(): pose.setdefault('bones',{}).setdefault(bn,{}).update(ov)
        applied.append(chain)
    actor['pose']=pose
    report={'actor_id':actor_id,'source_person':person_index,'depth_hint':depth_hint,'applied_chains':applied,'skipped':skipped,'method':'weak_monocular_backprojection_two_bone_ik'}
    return out,report
