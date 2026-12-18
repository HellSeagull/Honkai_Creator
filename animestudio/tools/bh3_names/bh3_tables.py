"""Icon name -> display name for HI3 weapons and stigmata, from decrypted cache files.
Rule (both tables): the icon path 'SpriteOutput/<Kind>Icons/<icon>' is a u16-length string that is
immediately preceded by [0x01][u32 name_text_id][0x01][u32 desc_text_id]. Names resolve via textmap.
Usage: python -I bh3_tables.py DECRYPTED_DIR OUT_DIR"""
import sys, os, re, struct, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textmap import TextMap
def near_name(d, i, T, back=320):
    """nearest [01][u32 name][01][u32 desc] before offset i whose two IDs both resolve"""
    for k in range(i-12, max(0,i-back), -1):
        if d[k]==1 and d[k+5]==1:
            n=T.text(struct.unpack_from('<I',d,k+1)[0])
            if n and T.text(struct.unpack_from('<I',d,k+6)[0]): return n
    return None
def figure_names(path, T):
    d=open(path,'rb').read(); out={}
    for m in re.finditer(rb'SpriteOutput/AvatarCardFigures/', d, re.I):
        i=m.start(); L=struct.unpack_from('<H',d,i-2)[0]
        try: icon=d[i:i+L].decode().rsplit('/',1)[1]
        except Exception: continue
        n=near_name(d,i,T)
        if n: out.setdefault(icon, n)
    return out
def pairs_before(d, i, T, back=420):
    """resolvable [01][u32 name][01][u32 desc] pairs before offset i, nearest first"""
    out=[]
    for k in range(i-12, max(0,i-back), -1):
        if d[k]==1 and d[k+5]==1:
            n=T.text(struct.unpack_from('<I',d,k+1)[0]); ds=T.text(struct.unpack_from('<I',d,k+6)[0])
            if n and ds: out.append((n,ds))
    return out
def first_pair_after(d, j, T, span=420):
    for k in range(j, min(len(d)-10, j+span)):
        if d[k]==1 and d[k+5]==1:
            n=T.text(struct.unpack_from('<I',d,k+1)[0]); ds=T.text(struct.unpack_from('<I',d,k+6)[0])
            if n and ds: return n,ds
    return None
SUFFIX=re.compile(r'[ /](Character Card|Rank-[Uu]p Stamp|Card/Stamp|Card/Soul).*$')
def battlesuits(src, T):
    """figure icon -> {'battlesuit':..,'costume':..}; base ids from the card table (1647223347)
    and from costume rows (3294728635), whose description starts with <color=..>Battlesuit</color>"""
    suit={}; cost={}
    for icon,n in figure_names(os.path.join(src,'1647223347.bin'),T).items():
        suit.setdefault(icon.split('_')[0], SUFFIX.sub('',n))
    d=open(os.path.join(src,'3294728635.bin'),'rb').read()
    for m in re.finditer(rb'SpriteOutput/AvatarCardFigures/', d):
        i=m.start(); L=struct.unpack_from('<H',d,i-2)[0]
        icon=d[i:i+L].decode('utf-8','replace').rsplit('/',1)[1]
        # row: ... [Event][desc '[Equip on: <suit>]'] [path] ... [costume name][desc '<color>suit</color>..']
        pa=first_pair_after(d,i+L,T)
        if not pa: continue
        name,desc=pa; b=re.match(r'<color=[^>]*>(.*?)</color>',desc)
        cost.setdefault(icon,(name, b.group(1) if b else None))
        if b: suit.setdefault(icon.split('_')[0], b.group(1))
    return suit,cost
def icon_names(path, kind, T):
    d=open(path,'rb').read(); out={}
    for m in re.finditer(rb'SpriteOutput/'+kind.encode()+rb'Icons/([\w\-]+)', d):
        i=m.start(); L=struct.unpack_from('<H',d,i-2)[0]
        if L>m.end()-i: continue
        icon=d[i:i+L].decode().rsplit('/',1)[1]
        if d[i-12]!=1 or d[i-7]!=1: continue
        name=T.text(struct.unpack_from('<I',d,i-11)[0])
        if name: out.setdefault(icon, name)
    return out
if __name__=='__main__':
    src,out=sys.argv[1],sys.argv[2]; os.makedirs(out,exist_ok=True)
    T=TextMap(os.path.join(src,'2359570149.bin'))
    for kind,f in (('Weapon','1269322018.bin'),('Stigmata','184925700.bin')):
        r=icon_names(os.path.join(src,f),kind,T)
        json.dump(r,open(os.path.join(out,kind.lower()+'_names.json'),'w',encoding='utf-8'),ensure_ascii=False,indent=1,sort_keys=True)
        print(kind,len(r))
    suit,cost=battlesuits(src,T)
    r={'battlesuit_by_base_id':suit,'costume_by_figure':{k:{'costume':a,'battlesuit':b} for k,(a,b) in cost.items()}}
    json.dump(r,open(os.path.join(out,'battlesuit_names.json'),'w',encoding='utf-8'),ensure_ascii=False,indent=1,sort_keys=True)
    print('Battlesuit base ids',len(suit),'costumes',len(cost))
