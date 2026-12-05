"""OpenPose/DWPose frame emission from canonical keypoint anchors."""
import numpy as np
from .projection import project_point

BODY18=['nose','neck','right_shoulder','right_elbow','right_wrist','left_shoulder','left_elbow','left_wrist','right_hip','right_knee','right_ankle','left_hip','left_knee','left_ankle','right_eye','left_eye','right_ear','left_ear']

def _flat(count):
    return [0.0]*(count*3)

def build_pose_frames(anchors_by_actor,camera,width,height,layout='openpose_18'):
    """anchors_by_actor: iterable of dicts mapping normalized keypoint name -> world xyz."""
    people=[]
    for anchors in anchors_by_actor:
        pose=_flat(18); foot=_flat(6); face=_flat(70); hr=_flat(21); hl=_flat(21)
        for i,name in enumerate(BODY18):
            if name in anchors:
                xy,d=project_point(camera,anchors[name],width,height)
                score=1.0 if np.isfinite(xy).all() and d>0 else 0.0
                x,y=(xy if np.isfinite(xy).all() else (0.0,0.0))
                pose[i*3:i*3+3]=[float(x),float(y),score]
        people.append({'pose_keypoints_2d':pose,'foot_keypoints_2d':foot,'face_keypoints_2d':face,'hand_right_keypoints_2d':hr,'hand_left_keypoints_2d':hl})
    return [{'canvas_width':int(width),'canvas_height':int(height),'people':people}]

def anchors_from_keypoints(keypoint_positions):
    """Normalize schema keypoint names to OpenPose snake-case names."""
    out={}
    for (layout,index,name),pos in keypoint_positions.items():
        n=name.replace(' ','_').replace('-','_').lower()
        aliases={'rightshoulder':'right_shoulder','rightelbow':'right_elbow','rightwrist':'right_wrist','leftshoulder':'left_shoulder','leftelbow':'left_elbow','leftwrist':'left_wrist','righthip':'right_hip','rightknee':'right_knee','rightankle':'right_ankle','lefthip':'left_hip','leftknee':'left_knee','leftankle':'left_ankle','righteye':'right_eye','lefteye':'left_eye','rightear':'right_ear','leftear':'left_ear'}
        out[aliases.get(n,n)]=pos
    return out
