"""Asset resolution helpers."""
from pathlib import Path
from urllib.parse import urlparse
from .glb import load_glb

def load_scene_meshes(scene,root='.'):
    root=Path(root); out={}
    for asset in scene.get('assets',[]):
        uri=asset.get('uri',''); parsed=urlparse(uri)
        if parsed.scheme and parsed.scheme!='file': raise ValueError(f'network asset URI not allowed in local-first core: {uri}')
        path=Path(parsed.path) if parsed.scheme=='file' else root/uri
        if asset.get('kind')=='glb': out[asset['id']]=load_glb(path)
        else: raise ValueError(f"unsupported asset kind {asset.get('kind')}")
    return out
