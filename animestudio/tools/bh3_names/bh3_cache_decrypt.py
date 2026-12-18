"""Feasibility: decrypt HI3 runtime data cache files (<crc>_<sha1>.unity3d).
Finding: each file is XORed with a per-file 512-byte repeating key (aligned to file start).
The key derivation is unknown, so the key is recovered statistically, column by column:
for column j (bytes at offsets j, j+512, ...) pick the key byte whose decryption best
matches a plaintext byte model (lots of 0x00, spaces and ASCII). Works when a file has
enough rows per column (roughly > 30 KB). Usage: python -I bh3_cache_decrypt.py SRC_DIR OUT_DIR [min_size]"""
import os, sys, math, collections
def model():
    p=[1.0]*256
    p[0]+=400
    for c in range(0x20,0x7f): p[c]+=30
    p[0x20]+=120
    for c in b'etaoinsrhl': p[c]+=40
    for c in range(1,16): p[c]+=40
    p[0xff]+=40; p[0x80]+=20
    t=sum(p); return [math.log(x/t) for x in p]
LP=model()
def recover_key(b):
    key=bytearray(512)
    for j in range(512):
        cnt=collections.Counter(b[j::512])
        cand={c^t for c,_ in cnt.most_common(8) for t in (0,0x20,1,0xff,0x65)}
        best=max(cand, key=lambda k: sum(v*LP[c^k] for c,v in cnt.items()))
        key[j]=best
    return bytes(key)
def decrypt(b,key):
    k=(key*(len(b)//512+1))[:len(b)]
    return (int.from_bytes(b,'little')^int.from_bytes(k,'little')).to_bytes(len(b),'little')
def quality(d):
    s=d[:200000]; return sum(1 for c in s if c==0 or 0x20<=c<0x7f)/len(s)
if __name__=='__main__':
    src,out=sys.argv[1],sys.argv[2]; mn=int(sys.argv[3]) if len(sys.argv)>3 else 30000
    os.makedirs(out,exist_ok=True)
    for f in sorted(os.listdir(src)):
        if not f[0].isdigit(): continue
        b=open(os.path.join(src,f),'rb').read()
        if len(b)<mn: continue
        key=recover_key(b); d=decrypt(b,key)
        q=quality(d)
        open(os.path.join(out,f.split('_')[0]+'.bin'),'wb').write(d)
        print(f"{f.split('_')[0]:>11} {len(b):>9} q={q:.2f}",flush=True)
