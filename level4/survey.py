from pathlib import Path
import json
import numpy as np
from PIL import Image, ImageDraw
def keys():
 d={}
 for l in Path('work/base/hires.txt').read_text().splitlines():
  if l.startswith('<tile>'):
   idx,t,p,x,y,li,_=l[6:].split(',');d[int(t,16),int(p,16)]=(int(idx),int(x),int(y))
 return d
rom=Path('work/rom/Karnov (USA).nes').read_bytes();chr=np.unpackbits(np.frombuffer(rom[16+131072:],np.uint8)).reshape(-1,16,8);tiles=chr[:,:8]+chr[:,8:]*2
palette=np.array(json.loads(Path('work/project/data/capture.json').read_text())['palette'],np.uint8)
def native(t,p,sprite=None):
 lut=np.zeros((4,4),'u1');lut[:,:3]=palette[np.array(list(int(p).to_bytes(4,'big')))&63];lut[:,3]=255
 if sprite is True or (sprite is None and p>>24==255):lut[0]=0
 return Image.fromarray(lut[tiles[t]])
