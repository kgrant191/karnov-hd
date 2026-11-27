from pathlib import Path
from collections import Counter
from PIL import Image,ImageDraw,ImageFont
import numpy as np
import argparse,json
P=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description='Rebuild the Karnov HD title and Stage 1 graphics pack.')
parser.add_argument('rom',type=Path,help='Matching USA .nes file')
parser.add_argument('--output',type=Path,default=P/'pack',help='Output directory for Mesen pack files')
args=parser.parse_args()
reference=json.loads((P/'data/capture.json').read_text())
palette=np.array(reference['palette'],np.uint8)
def pose_key(seq):
 return tuple(tuple(row) for row in seq)
def gather():
 return [(pose_key(rows),None) for rows in reference['hero']]
def objectposes():
 return {name:Counter({pose_key(shape):freq for shape,freq in shapes}) for name,shapes in reference['objects'].items()}
def entries(n):
 if n!=1560:raise ValueError('No layout captured for this frame')
 return reference['gate']
def drawpose(key,colors=(255,40,22,15)):
 w=max(x for x,y,t,h,v in key)+8;hgt=max(y for x,y,t,h,v in key)+8
 im=Image.new('RGBA',(w,hgt))
 cols=np.array([(*palette[c&63],255) if c!=255 else (0,0,0,0) for c in colors],np.uint8)
 for x,y,t,h,v in key:
  a=tiles[t]
  if h:a=a[:,::-1]
  if v:a=a[::-1]
  im.alpha_composite(Image.fromarray(cols[a]),(x,y))
 return im

from PIL import ImageFilter,ImageEnhance,ImageOps
from scipy import ndimage
import random,hashlib
rom=args.rom.read_bytes()
if hashlib.sha1(rom).hexdigest().upper()!='CE5DA31FF7E5783D4E64B8CA015602778C22C49B':
 raise SystemExit('The ROM does not match the recorded USA revision.')
offset=16+(512 if rom[6]&4 else 0)+rom[4]*16384
bits=np.unpackbits(np.frombuffer(rom[offset:],dtype=np.uint8)).reshape(-1,16,8)
tiles=bits[:,:8]+2*bits[:,8:]
out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
RES=Image.Resampling.LANCZOS
T=32
blank=Image.new('RGBA',(T,T))
def clear(w,h):return Image.new('RGBA',(w,h))
def cut(im,x,y,w=32,h=32):return im.crop((x,y,x+w,y+h))
def keycut(im):
 a=np.asarray(im.convert('RGB')).astype(int)
 r,g,b=a.transpose(2,0,1)
 fg=~((r>g+38)&(b>g+38)&(r>115)&(b>105))
 # Remove chroma noise in the empty gutters and eliminate magenta fringe.
 labs,n=ndimage.label(fg);sizes=np.bincount(labs.ravel());sizes[0]=0;fg=np.isin(labs,np.where(sizes>max(8,sizes.max()*.0005))[0])
 alpha=fg.astype('uint8')*255
 rgba=np.dstack([a.astype('uint8'),alpha]);rgba[~fg]=0
 im=Image.fromarray(rgba);return im.crop(im.getbbox())
def sheet(name,rows=2,cols=4):
 im=Image.open(P/'art'/(name+'-master.png'))
 return [keycut(im.crop((round(i%cols*im.width/cols),round(i//cols*im.height/rows),round((i%cols+1)*im.width/cols),round((i//cols+1)*im.height/rows)))) for i in range(rows*cols) if not(name=='action' and i==7)]
def keep_within(art,ref,allowed):
 # Match the original silhouette's extent. Constrain the outer contour only where the NES has no sprite tile.
 bx0,by0,bx1,by1=ref.getbbox();w,h=ref.size
 stage=clear(w*4,h*4);stage.alpha_composite(art.resize(((bx1-bx0)*4,(by1-by0)*4),RES),(bx0*4,by0*4))
 a=np.array(stage);allow=np.asarray(allowed.resize(stage.size,Image.Resampling.NEAREST))>0
 for y in range(a.shape[0]):
  ll=np.flatnonzero(allow[y]); aa=np.flatnonzero(a[y,:,3]>10)
  if not len(ll) or not len(aa):continue
  l,r=aa[0],aa[-1]+1;nl,nr=max(l,ll[0]),min(r,ll[-1]+1)
  if (nl!=l or nr!=r) and nr>nl:
   row=Image.fromarray(a[y:y+1,l:r]).resize((nr-nl,1),Image.Resampling.BICUBIC);a[y]=0;a[y,nl:nr]=np.asarray(row)[0]
 a[~allow]=0
 return Image.fromarray(a)
def painted_pose(key,art):
 ref=drawpose(key);allow=Image.new('L',ref.size);dd=ImageDraw.Draw(allow)
 for x,y,t,h,v in key:dd.rectangle((x,y,x+7,y+7),fill=255)
 im=keep_within(art,ref,allow);result={}
 for x,y,t,h,v in key:
  crop=cut(im,4*x,4*y)
  if h:crop=ImageOps.mirror(crop)
  if v:crop=ImageOps.flip(crop)
  result[t]=crop
 return result
def colorize(im,colors):
 a=np.array(im);l=np.array(im.convert('L'))
 v=np.array([list(bytes.fromhex(c)) for c in colors])
 val=np.stack([np.interp(l,np.linspace(0,255,len(v)),v[:,k]) for k in range(3)],axis=-1)
 return Image.fromarray(np.dstack([val.astype('uint8'),a[:,:,3]]))
hero={};others={};boss={}
walk=sheet('walk');action=sheet('action');enemy=sheet('enemies');ob=objectposes()
for i,(key,frames) in enumerate(gather()):hero.update(painted_pose(key,(walk+action)[i]))
# Third climbing frame used briefly between the two drawn climbing poses.
for k,freq in ob['hero'].items():
 if min(r[2] for r in k)==0x9a:hero.update(painted_pose(k,action[3]))
def ekey(g,i):return ob[g].most_common()[i][0]
for i,(g,j) in enumerate([('monk',2),('monk',3),('monk',4),('monk',1),('fly',2),('fly',1),('fly',0),('hover',0)]):
 others.update(painted_pose(ekey(g,j),enemy[i]))
# Shared lower body tiles stay the same between the two idle rock-thrower poses.
k=ekey('monk',0);over=painted_pose(k,enemy[0]);others.update({t:im for t,im in over.items() if t not in others})
others.update(painted_pose(ekey('hover',1),ImageOps.mirror(enemy[7])))
wingart=sheet('wing',2,3);wingposes=[pose_key(k) for k in reference['wing']];wings={}
for i,(pose,art) in enumerate(zip(wingposes,wingart)):
 for t,im in painted_pose(pose,art).items():wings.setdefault(t,im)
# Alternate flap and open-mouthed pose use the same anatomy with a small moving wing and jaw.
for k,cnt in ob['beast'].items():
 if min(z[2] for z in k) not in (0x220,0x222):continue
 if not any(z[2] in [0x22e,0x22f] for z in k):continue
 for t,im in painted_pose(k,wingart[1]).items():wings.setdefault(t,im)
boss.update(painted_pose(ekey('boss',0),keycut(Image.open(P/'art'/'boss-master.png'))))
# The attack arm replaces part of the belly in a handful of frames. Preserve the shared painted body where possible.
sref={r[2]:(r[0],r[1]) for r in ekey('boss',0)}
for k,f in ob['boss'].items():
 for x,y,t,h,v in k:
  if t not in boss and t>=0x2b2:
   same=next((u for u,(sx,sy) in sref.items() if sx==x and sy==y),None)
   if same is not None and np.array_equal(tiles[t],tiles[same]):boss[t]=boss[same]
# Build a crop for every tile of the guardian from the observed nametable placement.
stat={}
rows=[r for r in entries(1560) if not r[0] and (r[3]>=0x9c1 or r[3] in (0x9ae,0x9af))]
ref=clear(64,120);allow=Image.new('L',ref.size);dr=ImageDraw.Draw(allow)
for l,x,y,t,p,h,v in rows:
 mask=(tiles[t]!=1).astype(np.uint8)*255;ref.paste((255,255,255,255),(x,y-24,x+8,y-16),Image.fromarray(mask));dr.rectangle((x,y-24,x+7,y-17),fill=255)
extraRules=[]
unrestricted=Image.new('L',ref.size,255)
st=keep_within(keycut(Image.open(P/'art'/'sentinel-master.png')),ref,unrestricted)
layout=entries(1560)
for l,x,y,t,p,h,v in layout:
 if l or t!=0x901 or not 0<=x<64 or not 24<=y<144:continue
 sample=cut(st,x*4,(y-24)*4)
 if not sample.getbbox():continue
 anchor=min(rows,key=lambda r:abs(r[1]-x)+abs(r[2]-y))
 _,ax,ay,at,ap,_,_=anchor
 extraRules.append((t,p,sample,ax-x,ay-y,at,ap))
for l,x,y,t,p,h,v in rows:stat[t]=cut(st,x*4,(y-24)*4)
# The title overlay ends above the live start prompt. The publisher mark is drawn from the game's own tiles.
title=clear(1024,960)
d=ImageDraw.Draw(title);d.rectangle((24*4,39*4,232*4-1,156*4-1),fill='black')
orig=Image.open(P/'art'/'title-master.png').convert('RGB');v=np.array(orig);mask=np.max(v,axis=2)>55;lab,n=ndimage.label(mask);sz=np.bincount(lab.ravel());sz[0]=0
coords=np.argwhere(np.isin(lab,np.where(sz>100)[0]));y0,x0=coords.min(axis=0);y1,x1=coords.max(axis=0)+1
crest=orig.crop((x0-3,y0-3,x1+3,y1+3)).resize((768,442),RES)
title.paste(crest,(128,166))
# Keep the original red publisher logo whole where it overlaps the title cover.
logo=Image.open(P/'art/publisher-mark.png').convert('RGB');logo=logo.resize((72,64),Image.Resampling.NEAREST);title.paste(logo,(476,128))
d=ImageDraw.Draw(title);font=ImageFont.truetype(str(P/'fonts'/'DejaVuSans-Bold.ttf'),13);d.text((765,450),'TM',font=font,fill=(244,223,171,255),stroke_width=1,stroke_fill=(32,25,19,255))
# Draw the title credits at the original baselines while keeping the Start prompt live.
d.rectangle((0,181*4,1023,229*4),fill='black')
fontpath=str(P/'fonts'/'DejaVuSansMono.ttf')
for line,y in [('©1987 DATA EAST USA, INC.',184),('LICENSED BY',200),('NINTENDO OF AMERICA INC.',216)]:
 ff=ImageFont.truetype(fontpath,29)
 ink=clear(850,36);ImageDraw.Draw(ink).text((0,0),line,fill='#dde0e1',font=ff,anchor='lt')
 ink=ink.crop(ink.getbbox()).resize((29*len(line),27),RES)
 title.alpha_composite(ink,(32*4,y*4))
title.save(out/'title.png')
prompt=clear(1024,960);dr=ImageDraw.Draw(prompt)
dr.rectangle((84*4,166*4,172*4,178*4),fill='black')
dr.text((512,171*4+3),'PUSH START',font=ImageFont.truetype(str(P/'fonts'/'DejaVuSansMono-Bold.ttf'),34),anchor='mm',fill='#efca80')
prompt.save(out/'start.png')
sky=clear(1024,960);sk=Image.open(P/'art'/'sky-master.png').convert('RGB').resize((992,768),RES);sky.paste(sk,(32,0));sky.save(out/'desert.png')
# The captured 4x source tiles are indexed by their unscaled RGBA bytes.
# The editable PNGs provide the same edge treatment on every build platform.
base_index=json.loads((P/'base_art/index.json').read_text())
base_pages={i:Image.open(P/'base_art'/f'base{i}.png').convert('RGBA') for i in sorted({v[0] for v in base_index.values()})}
def xbr(im):
 sig=hashlib.sha256(im.convert('RGBA').tobytes()).hexdigest()
 if sig not in base_index:
  return im.resize((im.width*4,im.height*4),Image.Resampling.NEAREST)
 page,x,y=base_index[sig]
 return cut(base_pages[page],x,y)
def base(t,p):
 colors=np.array([[*palette[c&63],255] if c!=255 else [0,0,0,0] for c in p],np.uint8)
 return xbr(Image.fromarray(colors[tiles[t]]))
def stone(im,amp=9,seed=0):
 a=np.array(im);v=a[:,:,:3].astype(float);l=v.mean(axis=2);vpad=np.pad(l,1,mode='edge')
 bevel=(vpad[2:,1:-1]-vpad[:-2,1:-1])*.15+(vpad[1:-1,2:]-vpad[1:-1,:-2])*.11
 y,x=np.indices(l.shape);grain=(np.sin(x*1.9+y*.6)*.29+np.cos(x*.25+y*.93)*.31+np.sin(x*.54-y*.18+seed)*.17)*amp
 fac=np.minimum(1,l/45);a[:,:,:3]=np.clip(v+((bevel+grain)*fac)[:,:,None],0,255).astype(np.uint8);return Image.fromarray(a)
# Tileable hand-drawn courses. Generate both ends of each building part from the same block.
def bricks(w,h,c,unit=32,line=2):
 im=Image.new('RGB',(w,h));dr=ImageDraw.Draw(im);basecol=np.array(c)
 def col(v):return tuple(int(i) for i in np.clip(basecol+v,0,255))
 bh=unit//2
 for j,y in enumerate(range(-bh,h+bh,bh)):
  for k,x in enumerate(range(-unit+(j%2)*unit//2,w+unit,unit)):
   vary=(j*3+k*9)%13-6;dr.rectangle((x,y,x+unit-1,y+bh-1),fill=col(-43))
   dr.rectangle((x+line,y+1,x+unit-2,y+bh-3),fill=col(vary))
   dr.line((x+line+1,y+1,x+unit-4,y+1),fill=col(26+vary));dr.line((x+line+1,y+2,x+line+1,y+bh-5),fill=col(11+vary));dr.line((x+3,y+bh-3,x+unit-3,y+bh-3),fill=col(-16+vary))
 return stone(im.convert('RGBA'),10)
def wall(c,marked=False):
 im=Image.new('RGBA',(32,32),(*c,255));dr=ImageDraw.Draw(im);rng=random.Random(8)
 for _ in range(25 if marked else 10):
  x=rng.randrange(32);y=rng.randrange(32);delta=rng.choice([-7,-5,-3,4,5]);col=tuple(int(np.clip(v+delta,0,255)) for v in c);dr.line((x,y,min(x+rng.randrange(1,5),31),y),fill=col)
 return stone(im,4)
def pillar():
 az=Image.new('RGBA',(128,64));arr=np.array(az);y,x=np.indices((64,128));edge=.72+.25*np.sin((x+7)/133*np.pi);flute=(np.cos((x-3)*np.pi/8)*.085+np.cos((x-1)*np.pi/4)*.023)
 light=edge+flute+.012*np.sin(x*1.73+y*1.2)
 for j,c in enumerate((194,130,66)):arr[:,:,j]=np.clip(c*light+np.sin(x/8)*3,0,255)
 arr[:,:,3]=255;im=Image.fromarray(arr);dd=ImageDraw.Draw(im)
 # Horizontal highlight and recessed step of the capital. Its top is the original collision line.
 for yy,cc in [(0,'#f6cf87'),(2,'#e7b877'),(6,'#b58049'),(8,'#8b572f'),(11,'#e4b679'),(13,'#c68f52'),(16,'#79512d'),(18,'#b5894e')]:dd.line((0,yy,127,yy),fill=cc,width=2)
 dd.rounded_rectangle((0,0,127,10),radius=4,outline='#81532e',width=2);dd.line((5,1,122,1),fill='#f8da9b',width=2)
 for xx in [10,42,74,106]:
  dd.polygon([(xx+5,9),(xx+9,12),(xx+5,15),(xx+1,12)],fill='#946638')
 a=np.array(im);a[:2,:3,3]=0;a[:2,-3:,3]=0
 return Image.fromarray(a)
pi=pillar();column={};
for tt,xx,yy in [(0x90b,0,0),(0x90c,32,0),(0x900,96,0),(0x90d,0,32),(0x90e,32,32),(0x910,96,32)]:column[tt]=cut(pi,xx,yy)
def item(ch):
 im=Image.new('RGBA',(64,64),(25,23,32,255));dd=ImageDraw.Draw(im)
 dd.rounded_rectangle((1,1,62,62),radius=5,fill='#241e27',outline='#f0be66',width=3);dd.rounded_rectangle((5,5,58,58),radius=2,outline='#68462e',width=2)
 if ch==0:
  f=ImageFont.truetype(str(P/'fonts'/'DejaVuSerif-Bold.ttf'),48);dd.text((32,30),'K',font=f,anchor='mm',fill='#ffe9a4',stroke_width=1,stroke_fill='#b87638')
 if ch==1:
  dd.polygon([(13,18),(34,18),(34,32),(41,36),(49,35),(53,40),(48,46),(14,46)],fill='#ac6638',outline='#fed88e',width=2);dd.line((15,21,31,21),fill='#ffcd74',width=3);dd.line((15,44,46,44),fill='#eaa95e',width=3)
 if ch==2:
  dd.ellipse((12,23,48,52),fill='#49576b',outline='#aeb7c0',width=2);dd.ellipse((18,27,27,32),fill='#d4dcda');dd.rectangle((29,18,37,24),fill='#9e8b6b');dd.line([(33,19),(36,12),(43,15),(46,10)],fill='#d6954e',width=3);dd.line((47,8,52,5),fill='#fff2a1',width=2)
 if ch==3:
  for x in (17,43):dd.rectangle((x,11,x+4,52),fill='#d6a15a',outline='#f4cf85')
  for yy in (18,27,36,45):dd.rectangle((20,yy,43,yy+3),fill='#b98043',outline='#e6b46c')
 return im
icons={}
for j in range(4):
 im=item(j)
 for k in range(4):icons[0x980+j*2+k%2+(k//2)*16]=cut(im,k%2*32,k//2*32)
# Hand-finished building and terrain materials follow NES geometry and palette states.
des=bytes.fromhex('0F122717');skycol=bytes.fromhex('0F122202');gray=bytes.fromhex('0F0F1000');plaster=bytes.fromhex('0F371020')
def terrain(t,p):
 if p==des:
  if t in stat:return stat[t]
  if t in column:return column[t]
  if t==0x901:return blank
  if t==0x958:return bricks(32,32,(169,102,55),32)
  if t==0x903:return wall((158,101,58))
  if t in [0x904,0x905]:
   a=bricks(32,32, (171,117,69) if t==0x904 else (120,78,52),32)
   dd=ImageDraw.Draw(a)
   if t==0x904:dd.rectangle((0,0,31,5),fill='#e4b878');dd.line((0,6,31,6),fill='#74533e',width=2)
   return a
  if t in [0x961,0x908,0x909,0x90a,0x962,0x949]:
   a=wall((158,101,58));dd=ImageDraw.Draw(a)
   if t in [0x961,0x908,0x962]:dd.rectangle((0,0,31,7),fill='#dab379');dd.line((0,7,31,7),fill='#8b6547',width=2);dd.line((0,1,31,1),fill='#f5ce90')
   if t in [0x908,0x909,0x90a]:dd.line([(17,2 if t==0x908 else 24),(20,9 if t==0x908 else 28),(17,15 if t==0x908 else 31)],fill='#805432',width=2)
   if t in [0x949,0x962]:dd.line((29,0,29,31),fill='#825133',width=4)
   return a
  if 0x911<=t<=0x920 or t in [0x9ae,0x9af]:
   cols=np.array([[45,33,33,255],[0,0,0,0],[215,154,81,255],[129,81,46,255]],np.uint8);return stone(xbr(Image.fromarray(cols[tiles[t]])),13)
  if t in icons:return icons[t]
 if p==skycol and t in [0x900,0x901,0x903,0x904,0x90c,0x90e,0x910,*range(0x939,0x93e)]:return blank
 if p==gray:
  if t==0x901:return Image.new('RGBA',(32,32),(25,26,38,255))
  if t==0x958:return bricks(32,32,(80,83,92),32)
  if t in [0x97d,0x97e,0x96f]:
   mat=wall({0x97d:(98,104,112),0x97e:(114,119,125),0x96f:(73,78,88)}[t],True)
   if t==0x97d:
    dr=ImageDraw.Draw(mat);dr.line((0,30,31,30),fill='#5a6069');dr.line((0,31,31,31),fill='#71777d');dr.line((6,0,6,29),fill='#5c626a')
   return mat
  cols=np.array([[23,23,34,255],[35,36,47,255],[179,176,168,255],[110,118,129,255]],np.uint8);return stone(xbr(Image.fromarray(cols[tiles[t]])),15,t&7)
 if p==plaster:
  if t in [0x903,0x97f]:return wall((221,202,164) if t==0x903 else (213,193,156),t==0x97f)
  cols=np.array([[37,33,39,255],[200,166,122,255],[137,124,115,255],[225,209,177,255]],np.uint8);return stone(xbr(Image.fromarray(cols[tiles[t]])),8,t&7)
 return None
def variant(im,p,normal,kind):
 if p==normal:return im
 if p[1:]==bytes([15,15,15]):return Image.fromarray(np.dstack([np.zeros((32,32,3),np.uint8),np.array(im)[:,:,3]]))
 if kind=='hero' and p[1]==0x10 and p[2]==0x1c:return colorize(im,['151b29','244958','367480','6aa6ab','c7dcce'])
 if kind=='boss' and p[1]==0x30:return colorize(im,['32442b','9aa978','e9eed3','ffffed'])
 if p[1:]==bytes([40,22,15]) and kind=='monk':return colorize(im,['251c29','74442d','a67a43','d9ae68','f5d69c'])
 return ImageEnhance.Brightness(im).enhance(.48)
arch=sheet('architecture',2,2)
def fillprop(im,wh,back,extend=False):
 cp=im.resize(wh,RES);bg=Image.new('RGBA',wh,back)
 if extend:
  # A column's shaft repeats at varying heights; let the painted profile meet each side continuously.
  a=np.array(cp);rows=[]
  for r in a:
   ind=np.flatnonzero(r[:,3]>150)
   if len(ind):row=Image.fromarray(r[None,ind[0]:ind[-1]+1]).resize((wh[0],1),Image.Resampling.BICUBIC);rows.append(np.asarray(row)[0])
   else:rows.append(r)
  cp=Image.fromarray(np.asarray(rows))
 bg.alpha_composite(cp);return bg
# A capital over four horizontal cells plus a y-periodic shaft; the right-hand center cell is selected by its neighbor.
colart=fillprop(arch[0],(128,200),(0,0,0,0),True)
cap=colart.crop((0,0,128,47)).resize((128,32),RES)
shaft=colart.crop((0,80,128,136)).resize((128,32),RES)
shaft=Image.fromarray(np.concatenate([np.array(shaft)[:16],np.array(shaft)[:16][::-1]],axis=0))
for t,x,img in [(0x90b,0,cap),(0x90c,32,cap),(0x900,96,cap),(0x90d,0,shaft),(0x90e,32,shaft),(0x910,96,shaft)]:column[t]=cut(img,x,0)
for t,last,img in [(0x90c,0x900,cap),(0x90e,0x910,shaft)]:extraRules.append((t,int.from_bytes(des,'big'),cut(img,64,0),8,0,last,int.from_bytes(des,'big')))
architect={}
for pal,prop,bg in [(des,arch[2],(155,105,69,255)),(plaster,arch[3],(217,201,169,255)),(gray,arch[3],(98,104,112,255))]:
 wi=fillprop(prop,(64,128),bg)
 for row,ids in [(0,[0x93e,0x93f]),(1,[0x94e,0x94f]),(3,[0x95e,0x95f])]:
  for j,t in enumerate(ids):
   architect[(t,pal)]=cut(wi,j*32,row*32)
   if row==1:extraRules.append((t,int.from_bytes(pal,'big'),cut(wi,j*32,64),0,8,0x95e+j,int.from_bytes(pal,'big')))
for pal,prop,bg in [(skycol,arch[1],(65,59,69,255)),(des,arch[1],(128,83,49,255)),(gray,arch[1],(101,105,113,255))]:
 door=fillprop(prop,(128,192),bg)
 if pal==des:door=colorize(door,['322a2b','675039','9e6b39','c39c5a','e4c58d'])
 if pal==gray:door=colorize(door,['22252e','444854','717982','9dabb0','d4d6c9'])
 palint=int.from_bytes(pal,'big')
 ids=[[0x94a,0x94b,0x94b,0x94c]]+[[0x94d,0x903,0x903,0x95d]]*4+[[0x95a,0x95b,0x95b,0x95c]]
 for yy,rr in enumerate(ids):
  for xx,t in enumerate(rr):
   val=cut(door,xx*32,yy*32)
   if t!=0x903:architect.setdefault((t,pal),val)
   # Identify each repeated door panel by the nearer corner. Include another edge as an alternative when scrolled.
   for ax in ([0,3] if xx<=1 else [3,0]):
    ay=0 if yy<3 else 5
    if (xx,yy)==(ax,ay):continue
    extraRules.append((t,palint,val,(ax-xx)*8,(ay-yy)*8,ids[ay][ax],palint))
def orb(t,p):
 fade=p[1] in [0x18,0];cyan=p[1]==0x10
 im=clear(32,32);dr=ImageDraw.Draw(im)
 if t==0x30d: # A floating, rotating pickup.
  dr.ellipse((2,3,29,30),fill='#522036',outline='#391d30',width=2);dr.ellipse((4,4,27,26),fill='#b33b37');dr.ellipse((6,5,24,20),fill='#f37738');dr.ellipse((8,6,19,13),fill='#ffc260');dr.ellipse((9,6,14,10),fill='#fff0ad');dr.arc((5,7,25,27),15,116,fill='#e45839',width=2)
 else:
  big=t==0x337;box=(1,2,30,30) if big else (6,7,25,25)
  cs=['#243a67','#38aabd','#a7ffff','#f5ffff'] if cyan else ['#71273a','#e15827','#ffb133','#fff4ad']
  x,y,r,b=box;dr.ellipse(box,fill=cs[0]);dr.ellipse((x+2,y+2,r-2,b-2),fill=cs[1]);dr.polygon([((x+r)//2,y+2),(r-4,y+7),(r-6,b-3),(x+6,b-6),(x+4,y+8)],fill=cs[2]);dr.ellipse((x+6,y+5,r-9,b-9),fill=cs[3])
 return ImageEnhance.Brightness(im).enhance(.5) if fade else im
from stage_one import finish_stage
revision = finish_stage(P, reference['keys'], tiles, palette, sheet, painted_pose, drawpose,
                        enemy, boss, blank, variant, cut, colorize, arch, fillprop)
from town_revision import apply_revision
apply_revision(P, reference['keys'], drawpose, sheet, keycut, arch[3], revision, extraRules)
original_terrain = terrain
def terrain(t, p):
 replacement = revision.get((t, p))
 return replacement if replacement is not None else original_terrain(t, p)
# The ladder and projectiles are small gameplay cues with independent active frames.
for pal in [skycol,des]:
 for ix,t in enumerate((0x9be,0x9bf)):
  ladder=Image.new('RGBA',(64,32),(0,0,0,0))
  dd=ImageDraw.Draw(ladder)
  for x in [8,50]:
   dd.rectangle((x,0,x+6,31),fill='#453c48');dd.rectangle((x+1,0,x+4,31),fill='#b99364');dd.line((x+2,0,x+2,31),fill='#ffe2a5')
  dd.rectangle((13,11,51,18),fill='#4e3c41');dd.rectangle((13,12,51,15),fill='#b88e5f');dd.line((14,12,50,12),fill='#f2d4a0')
  section=cut(ladder,ix*32,0)
  architect[(t,pal)]=section
  if pal==skycol:
   # The same ladder overwrites empty sky in the desert and gray masonry in town.
   # Match the nearest intact wall tile on either side before filling the rung gaps.
   # At the boundary between the two houses the ladder covers the last
   # brick column. At the fortress window it covers the left half of the
   # recessed shutter. The tile immediately to its right identifies the row.
   behind_ladder = {
    0x96d: ((0x958,des),(0x958,des)),
    0x96f: ((0x940,gray),(0x96f,gray)),
    0x943: ((0x97e,gray),(0x942,gray)),
    0x955: ((0x97e,gray),(0x954,gray)),
    0x953: ((0x97e,gray),(0x952,gray)),
    0x97e: ((0x950,gray),(0x97e,gray)),
   }
   for right_neighbor, covered in behind_ladder.items():
    tile=terrain(*covered[ix]).copy()
    tile.alpha_composite(section)
    extraRules.append((t,int.from_bytes(pal,'big'),tile,16-ix*8,0,right_neighbor,int.from_bytes(gray,'big')))
   for neighbor in (0x97d,0x97e,0x96f,0x943,0x953,0x955):
    scene=terrain(neighbor,gray)
    if scene is None:continue
    tile=scene.copy();tile.alpha_composite(section)
    for dx in [-8-ix*8,16-ix*8]:extraRules.append((t,int.from_bytes(pal,'big'),tile,dx,0,neighbor,int.from_bytes(gray,'big')))
def make(t,p):
 if (t,p) in revision:return revision[t,p]
 if (t,p) in architect:return architect[t,p]
 if p[0]==255:
  if p[1:]!=bytes([15]*3) and t in (0x30d,0x335,0x337):return orb(t,p)
  if t in wings:return variant(wings[t],p,bytes.fromhex('FF28160F' if t<0x210 else 'FF292709'),'wing')
  if t in hero:return variant(hero[t],p,bytes.fromhex('FF28160F'),'hero')
  if t in boss:return variant(boss[t],p,bytes.fromhex('FF291909'),'boss')
  if t in others:
   normal=bytes.fromhex('FF10000F' if t<=0x167 else ('FF302914' if t<=0x195 else 'FF2A160F'));return variant(others[t],p,normal,'monk')
 if t//256==9:
  im=terrain(t,p)
  if im is not None:return im
 im=base(t,p)
 if len(set(p[1:]))<2:return im
 return stone(im,5 if p[0]==255 else 3)
keys={(t,bytes.fromhex(p)) for t,p in reference['keys']}
# Keep small atlas pages for MesenCE on macOS, and deduplicate genuinely identical art.
bitmaps=[];ix={};rules=[];defs={};condrules=[]
for t,p,im,dx,dy,anchor,ap in extraRules:
 key=im.tobytes()
 if key not in ix:ix[key]=len(bitmaps);bitmaps.append(im)
 pos=ix[key];idx=pos//1024;loc=pos%1024
 ident=(dx,dy,anchor,ap)
 cond=defs.setdefault(ident,f'neighbor{len(defs)}')
 condrules.append(f'[{cond}]<tile>{idx},{t:04X},{p:08X},{(loc%32)*32},{(loc//32)*32},1,N')
# During horizontal streaming the PPU can pair the new tile with the preceding
# column's palette. Limit these substitutions to the visible outside columns.
edge_pairs={0x969:gray,0x979:gray,0x97c:gray,0x977:plaster,0x97d:gray,0x97e:gray,0x950:gray}
for t,correct in edge_pairs.items():
 if (t,des) not in keys:continue
 im=make(t,correct).convert('RGBA');key=im.tobytes()
 if key not in ix:ix[key]=len(bitmaps);bitmaps.append(im)
 pos=ix[key];idx=pos//1024;loc=pos%1024
 for edge_name in ['leftStream','rightStream']:
  condrules.append(f'[{edge_name}]<tile>{idx},{t:04X},{des.hex().upper()},{(loc%32)*32},{(loc//32)*32},1,N')
for t,p in sorted(keys):
 im=make(t,p).convert('RGBA');key=im.tobytes()
 if key not in ix:ix[key]=len(bitmaps);bitmaps.append(im)
 pos=ix[key];idx=pos//1024;loc=pos%1024
 rules.append(f'<tile>{idx},{t:04X},{p.hex().upper()},{(loc%32)*32},{(loc//32)*32},1,N')
header=['<ver>109','<scale>4','<supportedRom>CE5DA31FF7E5783D4E64B8CA015602778C22C49B','<overscan>8,8,8,16']
for start in range(0,len(bitmaps),1024):
 page=bitmaps[start:start+1024];atlas=clear(1024,((len(page)+31)//32)*32)
 for i,im in enumerate(page):atlas.paste(im,((i%32)*32,(i//32)*32))
 name=f'tiles_{start//1024+1}.png';atlas.save(out/name);header.append('<img>'+name)
header += ['<options>disableSpriteLimit']+[f'<condition>{name},tileNearby,{x},{y},{a:04X},{p:08X}' for (x,y,a,p),name in defs.items()]
header+=['<condition>leftStream,positionCheckX,<,24','<condition>rightStream,positionCheckX,>=,232']
header+=['<condition>pushStart,tileAtPosition,89,169,08EF,0F20260F','<condition>titleCrest,tileAtPosition,42,42,0801,0F211101','<condition>titleMark,tileAtPosition,120,32,08E5,0F20260F','<condition>levelOneHud,tileAtPosition,25,198,09B9,0F122717','[titleCrest&titleMark]<background>title.png,1,0,0,30,0,0','[titleCrest&titleMark&pushStart]<background>start.png,1,0,0,31,0,0','[levelOneHud]<background>desert.png,1,0,0,0,0,0']
(out/'hires.txt').write_text('\n'.join(header+condrules+rules)+'\n')
print('keys',len(keys),'art tiles',len(bitmaps),'hero',len(hero),'boss',len(boss),'enemy',len(others),'statue',len(stat))

