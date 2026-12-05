"""Asset resolution helpers."""
from pathlib import Path
from urllib.parse import urlparse
from .glb import load_glb

def load_scene_meshes(scene,root='.'):
    root=Path(root); out={}
    for asset in scene.get('assets',[]):
        uri=asset.get('uri',''); parsed=urlparse(uri)
        if parsed.scheme and parsed.scheme!='file': raise ValueError(f'network asset URI not allowed in local-first core: {uri}')
        if parsed.scheme=='file':
            path=Path(parsed.path)
            if not path.is_absolute(): path=root/path
        else:
            rel=Path(uri)
            if rel.is_absolute() or '..' in rel.parts: raise ValueError(f'asset URI escapes local asset root: {uri}')
            path=root/rel
        try: path.resolve().relative_to(root.resolve())
        except ValueError: raise ValueError(f'asset URI escapes local asset root: {uri}') from None
        if asset.get('kind')=='glb': out[asset['id']]=load_glb(path)
        else: raise ValueError(f"unsupported asset kind {asset.get('kind')}")
    return out
