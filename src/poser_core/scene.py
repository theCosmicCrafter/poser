"""Scene loading convenience APIs."""
import json
from pathlib import Path
from .schema_validation import validate_scene_or_raise
from .serialization import scene_hash

def load_scene_json(text,strict=True):
    scene=json.loads(text)
    if strict: validate_scene_or_raise(scene)
    return scene

def load_scene_file(path,strict=True):
    return load_scene_json(Path(path).read_text(encoding='utf-8'),strict)

def scene_summary(scene):
    return {'id':scene.get('id'),'hash':scene_hash(scene),'actors':len(scene.get('entities',{}).get('actors',[])),'props':len(scene.get('entities',{}).get('props',[]))}
