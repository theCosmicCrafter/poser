"""Project-authored CC0 procedural test humanoid used by vertical-slice tests."""
import numpy as np
from .skeleton import forward_kinematics
from .coordinates import invert_trs
from .glb import MeshData

BONES=[
 ('hips',None,'hips',(0,1,0)),('spine','hips','spine',(0,.18,0)),('head','spine','head',(0,.48,0)),
 ('leftUpperArm','spine','leftUpperArm',(.18,.30,0)),('leftLowerArm','leftUpperArm','leftLowerArm',(.24,0,0)),('leftHand','leftLowerArm','leftHand',(.24,0,0)),
 ('rightUpperArm','spine','rightUpperArm',(-.18,.30,0)),('rightLowerArm','rightUpperArm','rightLowerArm',(-.24,0,0)),('rightHand','rightLowerArm','rightHand',(-.24,0,0)),
 ('leftUpperLeg','hips','leftUpperLeg',(.10,-.04,0)),('leftLowerLeg','leftUpperLeg','leftLowerLeg',(0,-.43,0)),('leftFoot','leftLowerLeg','leftFoot',(0,-.43,0)),
 ('rightUpperLeg','hips','rightUpperLeg',(-.10,-.04,0)),('rightLowerLeg','rightUpperLeg','rightLowerLeg',(0,-.43,0)),('rightFoot','rightLowerLeg','rightFoot',(0,-.43,0))]

def humanoid_skeleton():
    bones=[]
    for name,parent,role,t in BONES:
        bones.append({'name':name,'parent':parent,'humanoid_role':role,'rest_transform':{'translation':list(t),'rotation':[0,0,0,1],'scale':[1,1,1]}})
    # keypoint anchors in bone-local coordinates; approximate anatomy is sufficient for deterministic MVP projection.
    kp=[
      ('nose',0,'head',[0,.25,.08]),('neck',1,'spine',[0,.35,0]),
      ('right_shoulder',2,'rightUpperArm',[0,0,0]),('right_elbow',3,'rightLowerArm',[0,0,0]),('right_wrist',4,'rightHand',[0,0,0]),
      ('left_shoulder',5,'leftUpperArm',[0,0,0]),('left_elbow',6,'leftLowerArm',[0,0,0]),('left_wrist',7,'leftHand',[0,0,0]),
      ('right_hip',8,'rightUpperLeg',[0,0,0]),('right_knee',9,'rightLowerLeg',[0,0,0]),('right_ankle',10,'rightFoot',[0,0,0]),
      ('left_hip',11,'leftUpperLeg',[0,0,0]),('left_knee',12,'leftLowerLeg',[0,0,0]),('left_ankle',13,'leftFoot',[0,0,0]),
      ('right_eye',14,'head',[-.04,.22,.07]),('left_eye',15,'head',[.04,.22,.07]),('right_ear',16,'head',[-.09,.20,0]),('left_ear',17,'head',[.09,.20,0])]
    return {'id':'cc0-procedural-humanoid-skeleton','name':'CC0 procedural humanoid','asset_ref':'cc0-procedural-humanoid-glb','bones':bones,'keypoint_sets':[{'id':'procedural-openpose18','layout':'openpose_18','keypoints':[{'name':n,'index':i,'bone':b,'offset':o} for n,i,b,o in kp]}]}

def rest_world_positions(sk):
    fk=forward_kinematics(sk)
    return {n:m[:3,3] for n,m in fk.items()},fk

def box_segment(p0,p1,thick):
    p0=np.asarray(p0,float); p1=np.asarray(p1,float); axis=p1-p0
    L=np.linalg.norm(axis); axis=axis/L
    ref=np.array([0.,0.,1.]) if abs(axis[2])<.8 else np.array([1.,0.,0.])
    u=np.cross(axis,ref); u/=np.linalg.norm(u); v=np.cross(axis,u)
    corners=[]
    for y in (0,L):
        for su in (-1,1):
            for sv in (-1,1): corners.append(p0+axis*y+u*su*thick/2+v*sv*thick/2)
    # reorder duplicates intentionally simple: first four at start, next four at end
    verts=np.array(corners)
    idx=np.array([[0,1,2],[2,1,3],[4,6,5],[5,6,7],[0,4,1],[1,4,5],[2,3,6],[3,7,6],[0,2,4],[2,6,4],[1,5,3],[3,5,7]],dtype=np.int32)
    center=(p0+p1)/2; norms=verts-center
    norms=norms/np.linalg.norm(norms,axis=1)[:,None]
    return verts,norms,idx

def humanoid_mesh():
    sk=humanoid_skeleton(); pos,fk=rest_world_positions(sk)
    allv=[]; alln=[]; allt=[]; joints=[]; weights=[]; bindbone=[]
    def add(a,b,thick,bone):
        base=len(allv); v,n,t=box_segment(pos[a],pos[b],thick); allv.extend(v); alln.extend(n); allt.extend((t+base).tolist()); bindbone.extend([bone]*len(v))
    pos['headTop']=pos['head']+np.array([0,.28,0])
    add('hips','head',.26,'spine'); add('head','headTop',.20,'head')
    add('leftUpperArm','leftLowerArm',.09,'leftUpperArm'); add('leftLowerArm','leftHand',.08,'leftLowerArm')
    add('rightUpperArm','rightLowerArm',.09,'rightUpperArm'); add('rightLowerArm','rightHand',.08,'rightLowerArm')
    add('leftUpperLeg','leftLowerLeg',.11,'leftUpperLeg'); add('leftLowerLeg','leftFoot',.10,'leftLowerLeg')
    add('rightUpperLeg','rightLowerLeg',.11,'rightUpperLeg'); add('rightLowerLeg','rightFoot',.10,'rightLowerLeg')
    order=[b[0] for b in BONES]; inds={n:i for i,n in enumerate(order)}
    inv=np.stack([invert_trs(fk[n]) for n in order])
    j=np.zeros((len(allv),4),dtype=np.uint8); w=np.zeros((len(allv),4),dtype=np.float32)
    for i,b in enumerate(bindbone): j[i,0]=inds[b]; w[i,0]=1
    return MeshData(np.array(allv,float),np.array(alln,float),np.array(allt,dtype=np.int32),j,w,inv,(0.62,0.72,0.9)),sk

def write_glb(path,mesh):
    """Write the procedural mesh as a minimal standards-compliant GLB test asset."""
    import json,struct
    chunks=[]; views=[]; accessors=[]; offset=0
    def add(arr,ctype,atype,target=None):
        nonlocal offset
        raw=arr.tobytes(); pad=(4-len(raw)%4)%4; raw+=b'\0'*pad
        idx=len(chunks); chunks.append(raw); views.append({'buffer':0,'byteOffset':offset,'byteLength':len(arr.tobytes()),**({'target':target} if target else {})})
        comp={np.dtype('float32'):5126,np.dtype('uint16'):5123,np.dtype('uint8'):5121}[arr.dtype]
        count=len(arr); accessors.append({'bufferView':idx,'componentType':comp,'count':count,'type':atype})
        offset+=len(raw); return len(accessors)-1
    pos=add(np.asarray(mesh.positions,dtype=np.float32),5126,'VEC3',34962)
    nor=add(np.asarray(mesh.normals,dtype=np.float32),5126,'VEC3',34962)
    joints=add(np.asarray(mesh.joints,dtype=np.uint8),5121,'VEC4',34962)
    weights=add(np.asarray(mesh.weights,dtype=np.float32),5126,'VEC4',34962)
    inds=add(np.asarray(mesh.triangles,dtype=np.uint16).reshape(-1),5123,'SCALAR',34963)
    ib=np.stack([m.flatten(order='F') for m in mesh.inverse_bind]).astype(np.float32)
    ibm=add(ib,5126,'MAT4')
    # count for MAT4 accessor is matrix count, not element rows; fix after helper.
    accessors[ibm]['count']=len(mesh.inverse_bind)
    nodes=[{'name':'sa3d_skinned_mesh','mesh':0,'skin':0}]
    for name,parent,role,t in BONES: nodes.append({'name':name,'translation':list(t)})
    for i,(name,parent,role,t) in enumerate(BONES):
        if parent:
            pi=1+[b[0] for b in BONES].index(parent); nodes[pi].setdefault('children',[]).append(i+1)
    gltf={'asset':{'version':'2.0','generator':'poser-procedural-cc0'},'scene':0,'scenes':[{'nodes':[0,1]}],'nodes':nodes, 'skins':[{'joints':list(range(1,len(mesh.inverse_bind)+1)),'inverseBindMatrices':ibm}], 'meshes':[{'primitives':[{'attributes':{'POSITION':pos,'NORMAL':nor,'JOINTS_0':joints,'WEIGHTS_0':weights},'indices':inds,'material':0}]}], 'materials':[{'pbrMetallicRoughness':{'baseColorFactor':[float(x) for x in mesh.base_color]+[1.0],'metallicFactor':0,'roughnessFactor':1}}], 'buffers':[{'byteLength':offset}], 'bufferViews':views, 'accessors':accessors}
    binbuf=b''.join(chunks); js=json.dumps(gltf,separators=(',',':')).encode(); js+=b' '*(4-len(js)%4 if len(js)%4 else 0)
    total=12+8+len(js)+8+len(binbuf)
    with open(path,'wb') as f:
        f.write(struct.pack('<4sII',b'glTF',2,total)); f.write(struct.pack('<II',len(js),0x4E4F534A)); f.write(js); f.write(struct.pack('<II',len(binbuf),0x004E4942)); f.write(binbuf)
