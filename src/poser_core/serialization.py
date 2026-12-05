"""Deterministic JSON serialization and scene hashing."""
from __future__ import annotations
import copy, hashlib, json, math
from typing import Any

def _check_finite(x: Any, path='$'):
    if isinstance(x, float) and not math.isfinite(x): raise ValueError(f'non-finite number at {path}')
    if isinstance(x, dict):
        for k,v in x.items(): _check_finite(v, f'{path}.{k}')
    elif isinstance(x, list):
        for i,v in enumerate(x): _check_finite(v, f'{path}[{i}]')

def canonical_json(data: Any) -> str:
    """Canonical v1 JSON text: sorted keys, UTF-8 semantics, no whitespace/NaN.

    Python's shortest round-trip float formatting is used. Cross-language JCS
    fixture hardening is still required before external interchange.
    """
    _check_finite(data)
    return _canonical_dump(data)

def _js_number_string(x: float) -> str:
    """Format a finite float using ECMAScript JSON.stringify number rules."""
    if x == 0: return '0'
    sign='-' if x < 0 else ''
    r=repr(abs(x))
    if 'e' in r or 'E' in r:
        mant,ex=r.lower().split('e'); exp10=int(ex)
    else:
        mant=r; exp10=0
    if '.' in mant:
        whole,frac=mant.split('.'); raw=whole+frac; point=len(whole)+exp10
    else:
        raw=mant; point=len(mant)+exp10
    leading=len(raw)-len(raw.lstrip('0'))
    digits=(raw.lstrip('0') or '0').rstrip('0') or '0'
    point-=leading
    if point > 21 or point <= -6:
        mantissa=digits[0]+(('.'+digits[1:]) if len(digits)>1 else '')
        return sign+mantissa+'e'+('+' if point-1>=0 else '')+str(point-1)
    if point <= 0:
        return sign+'0.'+'0'*(-point)+digits
    if point >= len(digits):
        return sign+digits+'0'*(point-len(digits))
    return sign+digits[:point]+'.'+digits[point:]

def _canonical_dump(x: Any) -> str:
    if x is None or isinstance(x,(bool,int)) or isinstance(x,str): return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    if isinstance(x,float): return _js_number_string(x)
    if isinstance(x,list): return '['+','.join(_canonical_dump(v) for v in x)+']'
    if isinstance(x,dict): return '{'+','.join(json.dumps(str(k),ensure_ascii=False)+':'+_canonical_dump(x[k]) for k in sorted(x,key=lambda v:str(v).encode('utf-16-be')))+'}'
    raise TypeError(f'non-JSON type at canonical serialization: {type(x).__name__}')

def hash_payload(data: Any) -> bytes:
    return canonical_json(data).encode('utf-8')

def scene_hash(scene: dict) -> str:
    """SHA-256 of canonical scene with only provenance.created_at excluded."""
    d=copy.deepcopy(scene)
    if isinstance(d.get('provenance'),dict): d['provenance'].pop('created_at',None)
    return hashlib.sha256(hash_payload(d)).hexdigest()
