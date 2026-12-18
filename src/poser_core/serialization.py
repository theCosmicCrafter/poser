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
    return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(',', ':'), indent=None)

def hash_payload(data: Any) -> bytes:
    return canonical_json(data).encode('utf-8')

def scene_hash(scene: dict) -> str:
    """SHA-256 of canonical scene with only provenance.created_at excluded."""
    d=copy.deepcopy(scene)
    if isinstance(d.get('provenance'),dict): d['provenance'].pop('created_at',None)
    return hashlib.sha256(hash_payload(d)).hexdigest()
