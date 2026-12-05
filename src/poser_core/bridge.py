"""Core-safe out-of-process DCC bridge contracts and mockable file transport.

No bpy or GPL module is imported here. The file transport is the process boundary:
bridge adapters may be implemented in a DCC-hosted interpreter and communicate only
through canonical JSON request/response files.
"""
import json, time, uuid
from pathlib import Path
from .serialization import canonical_json

METHODS={'sa3d.capabilities.get','sa3d.scene.push','sa3d.scene.pull','sa3d.scene.ping','sa3d.render.request','sa3d.render.status','sa3d.render.fetch'}

def new_request(method,params=None,request_id=None):
    if method not in METHODS: raise ValueError(f'unsupported bridge method {method}')
    return {'bridge_version':1,'id':request_id or str(uuid.uuid4()),'method':method,'params':params or {}}

def write_json(path,obj):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.tmp.'+uuid.uuid4().hex)
    tmp.write_text(canonical_json(obj)+chr(10),encoding='utf-8')
    tmp.replace(path)

def read_json(path): return json.loads(Path(path).read_text(encoding='utf-8'))

class BlenderFileBridgeClient:
    """File-transport client for an out-of-process Blender adapter."""
    def __init__(self,root):
        self.root=Path(root); self.requests=self.root/'requests'; self.responses=self.root/'responses'
    def send(self,method,params=None,request_id=None):
        req=new_request(method,params,request_id); write_json(self.requests/(req['id']+'.request.json'),req); return req['id']
    def response_path(self,request_id): return self.responses/(request_id+'.response.json')
    def receive(self,request_id,timeout=5.0):
        p=self.response_path(request_id); end=time.time()+timeout
        while time.time()<end:
            if p.exists():
                r=read_json(p)
                if r.get('id')!=request_id: raise ValueError('bridge response id mismatch')
                if 'error' in r: raise RuntimeError(r['error'])
                return r.get('result')
            time.sleep(.01)
        raise TimeoutError('bridge response timeout')
    def call(self,method,params=None,timeout=5.0):
        rid=self.send(method,params); return self.receive(rid,timeout)

class MockBlenderBridgeServer:
    """Deterministic mock DCC adapter used by contract tests."""
    def __init__(self,root):
        self.root=Path(root); self.requests=self.root/'requests'; self.responses=self.root/'responses'; self.state=self.root/'state'; self.scene=None; self.jobs={}
    def process_once(self):
        files=sorted(self.requests.glob('*.request.json'))
        if not files: return False
        p=files[0]; req=read_json(p)
        try: resp={'bridge_version':1,'id':req['id'],'result':self.handle(req['method'],req.get('params',{}),req['id'])}
        except Exception as e: resp={'bridge_version':1,'id':req['id'],'error':str(e)}
        write_json(self.responses/(req['id']+'.response.json'),resp)
        p.unlink(); return True
    def handle(self,method,params,rid):
        if method=='sa3d.capabilities.get': return {'adapter':'mock-blender','blender_version':'mock-5.2-lts','methods':sorted(METHODS),'coordinate_system':'blender-right-handed-z-up-meter'}
        if method=='sa3d.scene.ping': return {'ok':True}
        if method=='sa3d.scene.push':
            self.scene=params.get('scene'); write_json(self.state/'scene.json',self.scene); return {'ok':True,'entities':len(self.scene.get('entities',{}).get('actors',[]))+len(self.scene.get('entities',{}).get('props',[]))}
        if method=='sa3d.scene.pull':
            if self.scene is None: raise ValueError('no scene pushed')
            return {'scene':self.scene}
        if method=='sa3d.render.request':
            job='job-'+rid; self.jobs[job]={'status':'complete','passes_zip_path':str(self.state/(job+'.zip'))}; return {'job_id':job}
        if method=='sa3d.render.status': return self.jobs.get(params.get('job_id'),{'status':'missing'})
        if method=='sa3d.render.fetch': return {'job_id':params.get('job_id'),'passes_zip_path':self.jobs.get(params.get('job_id'),{}).get('passes_zip_path')}
        raise ValueError('unsupported method')
