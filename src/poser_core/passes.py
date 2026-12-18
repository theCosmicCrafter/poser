"""Conditioning pass encoding helpers."""
import numpy as np

def encode_depth(depth,near,far,bit_depth=16):
    depth=np.asarray(depth,float)
    valid=np.isfinite(depth)
    d=np.clip(np.where(valid,depth,far),near,far)
    t=(d-near)/(far-near); x=1-t
    N=(1<<bit_depth)-1 if bit_depth<32 else float(2**32-1)
    geom=1+np.floor(x*(N-1)+0.5)
    return np.where(valid,geom,0).astype(np.uint16 if bit_depth<=16 else np.uint32)

def encode_normals01(n): return np.clip(np.asarray(n)*0.5+0.5,0,1)
def quantize_u8(x): return np.floor(np.clip(x,0,1)*255+0.5).astype(np.uint8)
def srgb_encode(linear):
    x=np.clip(np.asarray(linear),0,1)
    return np.where(x<=0.0031308,12.92*x,1.055*np.power(x,1/2.4)-0.055)
