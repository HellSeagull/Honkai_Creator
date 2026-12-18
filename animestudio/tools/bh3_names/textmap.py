"""HI3 text map (decrypted cache file, e.g. 2359570149 = English).
Layout (offsets in the decrypted file):
  0..128  header (unknown)   133: u32 total string-area size?   137: u32 count+? (568499)
  142: N entries [i32 text_id][u8 flag=1], sorted ascending as signed; the last entry has no flag byte
  then N u32 offsets; string record at off+133 = [u32 off+4][u16 len][utf-8 bytes]
N is found by scanning while the flag byte is 1."""
import struct
class TextMap:
    def __init__(self, path):
        d=open(path,'rb').read(); p=142; n=0
        while d[p+4]==1: p+=5; n+=1
        n+=1; ids=[struct.unpack_from('<i',d,142+5*k)[0] for k in range(n)]
        offs=struct.unpack_from('<%dI'%n,d,p+4)
        self.m={}
        for i,o in zip(ids,offs):
            q=o+133; v,L=struct.unpack_from('<IH',d,q)
            if v==o+4: self.m[i]=d[q+6:q+6+L].decode('utf-8','replace')
    def text(self, tid):
        if tid>=2**31: tid-=2**32
        return self.m.get(tid)
