import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';

const el=id=>document.getElementById(id);
const syncKey=new URLSearchParams(location.search).get('sync');
const view=el('view'), jsonBox=el('json'), boneSel=el('bone');
let sceneDoc=null, jointObjects={}, lineGroup=null;
let renderer;
if(navigator.gpu){
 try{
  const mod=await import('three/addons/renderers/webgpu/WebGPURenderer.js');
  const Cls=mod.default||mod.WebGPURenderer; renderer=new Cls({antialias:true}); await renderer.init(); renderer.userData={backend:'webgpu'};
 }catch(e){console.warn('WebGPU initialization failed; falling back to WebGL2',e)}
}
if(!renderer){renderer=new THREE.WebGLRenderer({antialias:true}); renderer.userData={backend:'webgl2'}}
renderer.setSize(view.clientWidth,view.clientHeight); view.appendChild(renderer.domElement);
const scene3=new THREE.Scene(); scene3.background=new THREE.Color(0x151515);
const camera=new THREE.PerspectiveCamera(35,view.clientWidth/view.clientHeight,.05,100); camera.position.set(0,1.2,4);
const controls=new OrbitControls(camera,renderer.domElement); controls.target.set(0,1,0); controls.update();

function activeCamera(){return sceneDoc.cameras.find(c=>c.id===(sceneDoc.active_camera||sceneDoc.cameras[0].id))||sceneDoc.cameras[0]}
function applySceneCamera(){
 if(!sceneDoc?.cameras?.length)return; const cam=activeCamera(),tr=cam.transform; if(!tr)return;
 camera.position.set(...tr.translation); camera.quaternion.set(...tr.rotation); camera.updateMatrixWorld();
 const dir=new THREE.Vector3(); camera.getWorldDirection(dir); const dist=Math.max(1,controls.target.distanceTo(camera.position));
 controls.target.copy(camera.position).add(dir.multiplyScalar(dist)); controls.update();
}
function commitCamera(){
 if(!sceneDoc?.cameras?.length)return; const cam=activeCamera(); cam.transform=cam.transform||{translation:[0,0,0],rotation:[0,0,0,1],scale:[1,1,1]};
 cam.transform.translation=camera.position.toArray(); const q=canonQuat(camera.quaternion.clone()); cam.transform.rotation=[q.x,q.y,q.z,q.w].map(v=>+v.toFixed(8)); commit();
}
controls.addEventListener('end',commitCamera);

scene3.add(new THREE.HemisphereLight(0xffffff,0x222233,1.2)); const grid=new THREE.GridHelper(4,20,0x444444,0x333333); scene3.add(grid);

function canonicalize(x){
 if(Array.isArray(x))return '['+x.map(canonicalize).join(',')+']';
 if(x&&typeof x==='object')return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonicalize(x[k])).join(',')+'}';
 return JSON.stringify(x);
}
function hashPayload(doc){const c=structuredClone(doc); if(c.provenance)delete c.provenance.created_at; return canonicalize(c)}
async function updateHash(){const bytes=new TextEncoder().encode(hashPayload(sceneDoc)); const h=await crypto.subtle.digest('SHA-256',bytes); el('hash').textContent=[...new Uint8Array(h)].map(x=>x.toString(16).padStart(2,'0')).join('')}
function commit(){
 const text=JSON.stringify(sceneDoc,null,2); jsonBox.value=text; updateHash(); rebuild();
 if(syncKey)localStorage.setItem(syncKey,JSON.stringify({scene_json:text,updated:Date.now()}));
}
function canonQuat(q){if(q.w<0||(Math.abs(q.w)<1e-12&&[q.x,q.y,q.z].find(v=>Math.abs(v)>1e-12)<0)){q.x*=-1;q.y*=-1;q.z*=-1;q.w*=-1}return q}
function eulerToQuat(x,y,z){const e=new THREE.Euler(x*Math.PI/180,y*Math.PI/180,z*Math.PI/180,'XYZ'); const q=canonQuat(new THREE.Quaternion().setFromEuler(e)); return [q.x,q.y,q.z,q.w].map(v=>+v.toFixed(8))}
function trs(t){const m=new THREE.Matrix4(),q=new THREE.Quaternion(...t.rotation),s=new THREE.Vector3(...(t.scale||[1,1,1])); return m.compose(new THREE.Vector3(...t.translation),q,s)}
function fkWorld(){
 const sk=sceneDoc.skeletons[0], actor=sceneDoc.entities.actors[0], pose=actor.pose?.bones||{}, bones=Object.fromEntries(sk.bones.map(b=>[b.name,b])), out={};
 function calc(n){if(out[n])return out[n]; const b=bones[n], rest=structuredClone(b.rest_transform),ov=pose[n]||{}; for(const k of['translation','rotation','scale'])if(ov[k])rest[k]=ov[k]; const local=trs(rest); const m=b.parent?calc(b.parent).clone().multiply(local):local; out[n]=m; return m}
 for(const b of sk.bones)calc(b.name);
 if(actor.transform){const am=trs(actor.transform); for(const n of Object.keys(out))out[n]=am.clone().multiply(out[n])}
 return {sk,actor,world:out};
}
function rebuild(){
 if(!sceneDoc)return; if(lineGroup)scene3.remove(lineGroup); lineGroup=new THREE.Group(); jointObjects={};
 const {sk,world}=fkWorld(); const mat=new THREE.MeshStandardMaterial({color:0x77aaff,roughness:.7}); const selmat=new THREE.MeshStandardMaterial({color:0xffaa33,roughness:.5});
 for(const b of sk.bones){const p=new THREE.Vector3().setFromMatrixPosition(world[b.name]); const s=new THREE.Mesh(new THREE.SphereGeometry(b.name.includes('Hand')||b.name.includes('Foot')?.035:.025,12,8),boneSel.value===b.name?selmat:mat); s.position.copy(p); s.userData.bone=b.name; s.onClick=()=>{boneSel.value=b.name;rebuild()}; jointObjects[b.name]=s; lineGroup.add(s); if(b.parent){const pp=new THREE.Vector3().setFromMatrixPosition(world[b.parent]); const g=new THREE.BufferGeometry().setFromPoints([pp,p]); lineGroup.add(new THREE.Line(g,new THREE.LineBasicMaterial({color:0x8ecafc})))}}
 scene3.add(lineGroup);
}
function loadText(text){sceneDoc=JSON.parse(text); applySceneCamera(); const bones=sceneDoc.skeletons?.[0]?.bones||[]; boneSel.replaceChildren(...bones.map(b=>{const o=document.createElement('option');o.value=b.name;o.textContent=b.name;return o})); commit()}
async function loadFixture(){const r=await fetch('./procedural_vertical_slice.json'); loadText(await r.text())}

if(syncKey){
 try{const payload=JSON.parse(localStorage.getItem(syncKey)||'{}'); if(payload.scene_json)loadText(payload.scene_json)}catch(e){console.warn('invalid synced scene payload',e)}
}
el('loadFixture').onclick=loadFixture;
el('file').onchange=e=>e.target.files[0]?.text().then(loadText);
jsonBox.onchange=()=>loadText(jsonBox.value);
el('applyFk').onclick=()=>{const a=sceneDoc.entities.actors[0]; a.pose=a.pose||{bones:{}}; a.pose.bones[boneSel.value]={rotation:eulerToQuat(+el('rx').value,+el('ry').value,+el('rz').value)}; commit()};
el('download').onclick=()=>{const blob=new Blob([JSON.stringify(sceneDoc,null,2)],{type:'application/json'}); const a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download='sa3d_scene.json'; a.click()};
function animate(){requestAnimationFrame(animate); controls.update(); renderer.render(scene3,camera)} animate();
new ResizeObserver(()=>{camera.aspect=view.clientWidth/view.clientHeight;camera.updateProjectionMatrix();renderer.setSize(view.clientWidth,view.clientHeight)}).observe(view);

const CHAINS={left_arm:['leftUpperArm','leftLowerArm','leftHand'],right_arm:['rightUpperArm','rightLowerArm','rightHand'],left_leg:['leftUpperLeg','leftLowerLeg','leftFoot'],right_leg:['rightUpperLeg','rightLowerLeg','rightFoot']};
function roleBone(sk,role){const b=sk.bones.find(x=>x.humanoid_role===role); if(!b)throw Error('missing '+role); return b.name}
function qmul(a,b){return new THREE.Quaternion().multiplyQuaternions(a,b)}
function qinv(q){return new THREE.Quaternion(q.x,q.y,q.z,q.w).invert()}
function worldQuat(m){const p=new THREE.Vector3(),q=new THREE.Quaternion(),s=new THREE.Vector3(); m.decompose(p,q,s); return q}
function solveIk(chain,target){
 const {sk,actor,world}=fkWorld(); const names=CHAINS[chain].map(r=>roleBone(sk,r)); const [rn,mn,en]=names;
 const A=new THREE.Vector3().setFromMatrixPosition(world[rn]),B=new THREE.Vector3().setFromMatrixPosition(world[mn]),C=new THREE.Vector3().setFromMatrixPosition(world[en]);
 const l1=B.distanceTo(A),l2=C.distanceTo(B),T=target.clone(); let toT=T.clone().sub(A),dist=toT.length(); if(dist>l1+l2){T.copy(A).add(toT.normalize().multiplyScalar(l1+l2-1e-9));dist=l1+l2-1e-9}
 const d=T.clone().sub(A).normalize(); let n=new THREE.Vector3().crossVectors(B.clone().sub(A),C.clone().sub(B)); if(n.length()<1e-10)n=new THREE.Vector3().crossVectors(d,new THREE.Vector3(0,0,1)); n.normalize();
 const cosA=Math.max(-1,Math.min(1,(l1*l1+dist*dist-l2*l2)/(2*l1*dist))),sinA=Math.sqrt(Math.max(0,1-cosA*cosA));
 const e=new THREE.Vector3().crossVectors(n,d).normalize(); const cand=[1,-1].map(s=>A.clone().add(d.clone().multiplyScalar(l1*cosA)).add(e.clone().multiplyScalar(s*l1*sinA))); const Bp=cand[0].distanceToSquared(B)<cand[1].distanceToSquared(B)?cand[0]:cand[1];
 const q1=new THREE.Quaternion().setFromUnitVectors(B.clone().sub(A).normalize(),Bp.clone().sub(A).normalize());
 const v2=C.clone().sub(B).applyQuaternion(q1); const q2=new THREE.Quaternion().setFromUnitVectors(v2.normalize(),T.clone().sub(Bp).normalize());
 const Rw1=worldQuat(world[rn]),Rw2=worldQuat(world[mn]); const q1w=qmul(q1,Rw1),q2w=qmul(qmul(q2,q1),Rw2);
 const boneMap=Object.fromEntries(sk.bones.map(b=>[b.name,b])); const pn=boneMap[rn].parent; let q1l=q1w;
 if(pn)q1l=qmul(qinv(worldQuat(world[pn])),q1w);
 const q2l=qmul(qinv(q1w),q2w);
 actor.pose=actor.pose||{bones:{}}; actor.pose.bones[rn]={rotation:[q1l.x,q1l.y,q1l.z,q1l.w]}; actor.pose.bones[mn]={rotation:[q2l.x,q2l.y,q2l.z,q2l.w]}; commit();
}
el('applyIk').onclick=()=>solveIk(el('chain').value,new THREE.Vector3(+el('tx').value,+el('ty').value,+el('tz').value));
