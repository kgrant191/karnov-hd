from actors import *
import shutil
OUT=Path('work/review');OUT.mkdir(exist_ok=True)
for f in Path('work/base').iterdir():shutil.copy(f,OUT/f.name)
origin=Path('work/base/hires.txt').read_text().splitlines();header=[];defs=[];rules=[];reg=[];bitmaps=[];locations={};bycond={};empty=Image.new('RGBA',(32,32))
def rule(t,p,im,cond='',brightness=1):
 im=im.convert('RGBA');raw=im.tobytes()
 if raw not in locations:locations[raw]=len(bitmaps);bitmaps.append(im)
 i=locations[raw];where=f'<tile>{4+i//1024},{t:04X},{p:08X},{i%32*32},{i%1024//32*32},{brightness:g},N'
 line=('['+cond+']' if cond else '')+where
 (rules if cond else reg).append(line)
def nearby(dx,dy,t,p,kind='tileNearby'):
 key=kind,dx,dy,t,p
 if key not in bycond:
  name=f'alpNear{len(bycond)}';bycond[key]=name;defs.append(f'<condition>{name},{kind},{dx},{dy},{t:04X},{p:08X}')
 return bycond[key]
def crop(im,x,y):return im.crop((x,y,x+32,y+32))
def keyed(im):
 a=np.array(im.convert('RGB')).astype('i2');red,green,blue=a.transpose(2,0,1);mask=~((red>green+45)&(blue>green+45)&(red>110)&(blue>105));a=np.dstack((a,mask*255)).astype('u1');a[~mask]=0;out=Image.fromarray(a);return out.crop(out.getbbox())
def cell(path,i,rows,cols):
 im=Image.open(path);w,h=im.size;x=i%cols;y=i//cols
 return keyed(im.crop((w*x//cols,h*y//rows,w*(x+1)//cols,h*(y+1)//rows)))
def fit(pose,src):
 # Clip the sprite to the hardware footprint, fitting art inside each changing row of OAM cells.
 native_ref=draw(pose);left,top,right,bottom=native_ref.getbbox();w,h=native_ref.size;c=Image.new('RGBA',(w*4,h*4))
 c.alpha_composite(src.resize((4*(right-left),4*(bottom-top)),Image.Resampling.LANCZOS),(left*4,top*4))
 arr=np.asarray(c).copy();allow=np.zeros((4*h,4*w),'bool')
 for x,y,t,m,v,p in pose:allow[4*y:4*y+32,4*x:4*x+32]=True
 for y in range(4*h):
  ix=np.flatnonzero(arr[y,:,3]>8);ax=np.flatnonzero(allow[y])
  if len(ix)==0 or len(ax)==0:continue
  lo,hi=ix[0],ix[-1]+1;nl,nh=max(lo,ax[0]),min(hi,ax[-1]+1)
  if nh>nl and (nl!=lo or nh!=hi):
   row=Image.fromarray(arr[y:y+1,lo:hi]).resize((nh-nl,1),Image.Resampling.LANCZOS);arr[y]=0;arr[y,nl:nh]=np.asarray(row)[0]
 arr[~allow]=0;c=Image.fromarray(arr);out={}
 for x,y,t,m,v,p in pose:
  a=crop(c,4*x,4*y)
  if m:a=ImageOps.mirror(a)
  if v:a=ImageOps.flip(a)
  out[t]=a
 return out
def tint(im,colors):
 a=np.asarray(im);lum=np.asarray(im.convert('L'));c=np.array(colors);rgb=np.stack([np.interp(lum,np.linspace(0,255,len(c)),c[:,i]) for i in range(3)],axis=-1);return Image.fromarray(np.dstack((rgb.astype('u1'),a[:,:,3])))
cool=[(12,25,43),(24,74,89),(59,141,154),(129,207,214),(219,252,249)]
gold=[(37,32,25),(110,83,40),(200,153,78),(245,222,158),(255,250,227)]
hot=[(58,21,17),(135,44,25),(207,88,33),(255,170,76),(255,243,179)]
black=[(0,0,0)]*5
sky=Image.new('RGB',(1024,960));sky.paste(Image.open('work/alpine.png').resize((1024,800),Image.Resampling.LANCZOS));sky.save(OUT/'alpine-sky.png',optimize=True)
defs+=['<condition>alpine,memoryCheckConstant,0013,==,2C']
for i,(color,light) in enumerate([(0x31,1),(0x21,.71),(0x11,.42),(0x01,.17)]):
 name=f'alpineLight{i}';defs.append(f'<condition>{name},ppuMemoryCheckConstant,3F01,==,{color:02X}');gate=f'alpine&{name}'
 header.append(f'[{gate}]<background>alpine-sky.png,{light},0,0,0,0,0')
# Read every distinct palette and cell from gameplay, keeping all palette-specific lookups exact.
observed=json.loads(Path('work/stage4-observed.json').read_text())
bskeys=set(map(tuple,observed['background']));skeys=set(map(tuple,observed['sprites']))
# During checkpoint setup the PPU can briefly render the next cave row with
# sprite-bank indices and a white debug-looking palette. The screen is in its
# black loading interval until the normal background bank is ready.
defs.append('<condition>alpineSetup,memoryCheckConstant,0010,==,0A')
for t,p in sorted(bskeys):
 if 0x500<=t<0x578 and p==0x0f202020:
  rule(t,p,Image.new('RGBA',(32,32),(0,0,0,255)),'alpine&alpineSetup')
# Draw physical terrain from the same nametable cells that the game scrolls
# and changes when a bomb opens a tunnel. Only empty sky is transparent.
from terrain import floor_tiles, paint_volcanoes
painted=floor_tiles()
with Image.open('work/volcano.png') as artwork:
 volcano_warnings=paint_volcanoes(painted,artwork)
for t,im in volcano_warnings.items():
 rule(t,0xff0f2616,im,'alpine')
rails=[get(0x9be+i,0x0f122202) for i in range(2)]
for i,rail in enumerate(rails):
 recess=painted[0x6f+i].copy()
 recess.alpha_composite(rail)
 painted[0x6f+i]=recess
fade={0x0f211101:.71,0x0f11010f:.42,0x0f010f0f:.17,0x0f080f0f:.17}
# Scroll splits can briefly combine a terrain cell with a neighboring palette,
# even within a scanline. Register every terrain cell in each stage palette.
ground_palettes={p for t,p in bskeys if 0xb00<=t<=0xb77}
for t,p in sorted((0xb00+tile,pal) for tile in painted for pal in ground_palettes):
 im=painted[t-0xb00]
 if len(set(p.to_bytes(4,'big')))==1 and p not in (0x30303030,0x16161616):
  rule(t,p,Image.new('RGBA',(32,32),(0,0,0,255)),'alpine')
 else:
  rule(t,p,im,'',fade.get(p,1))
# A saved movie can switch to a bright all-white frame while detonating a bomb.
# Match its palette only during gameplay and display the same map.
defs+=['<condition>alpineFlash,ppuMemoryCheckConstant,3F01,==,30','<condition>alpineRed,ppuMemoryCheckConstant,3F01,==,16','<condition>alpinePlay,memoryCheckConstant,0010,==,0B']
for typ in ('alpineFlash','alpineRed'):
 for row in list(header):
  if '[alpine&alpineLight0&' in row or row.startswith('[alpine&alpineLight0]'):
   header.append(row.replace('alpineLight0',typ+'&alpinePlay'))
# Shared inventory, icons and HUD glyphs have palette-specific copies.
for t,p in sorted(bskeys):
 if t<0x980 or t>0x9bf or (t,p) in k:continue
 im=next((im for ref in [0x0f122717,0x0f3b2b1b,0x0f122202,0x0f312111] if (im:=get(t,ref)) is not None),None)
 if t in (0x9be,0x9bf):im=rails[t-0x9be]
 if im is not None:
  light=.0 if p==0x0f0f0f0f else .4 if p==0x0f010f0f else .65 if p==0x0f11010f else 1.
  rule(t,p,im,'alpine',light)
# Full poses are sliced only after fitting into their original OAM footprints.
poses=json.loads(Path('work/poses.json').read_text())
boss_tiles={};boss_pose={}
for pic,index in enumerate([0,3,2,1]):
 pose=poses[index][0];mapped=fit(pose,cell('work/boss.png',pic,2,2));boss_pose[index]=mapped
 for t,im in mapped.items():boss_tiles.setdefault(t,im)
# The original occasionally selects the other CHR bank one frame before its
# OAM layout changes. Recognize the arrangement and reuse the pose at those coordinates.
for variant,normal,mark in ((6,1,0x598),(8,3,None),(9,0,0x5d8)):
 source={tuple(row[:2]):boss_pose[normal][row[2]] for row in poses[normal][0]}
 pose=poses[variant][0];pal=pose[0][-1]
 anchor=next((q for q in pose if q[2]==mark),None)
 for x,y,t,h,v,_ in pose:
  condition='alpine'
  if anchor:
   target=anchor if t!=anchor[2] else next(q for q in pose if q[0]==0 and q[1]==16)
   condition+='&'+nearby((target[0]-x)*(-1 if h else 1),(target[1]-y)*(-1 if v else 1),target[2],pal,'spriteNearby')
  im=source[x,y];rule(t,pal,tint(im,gold) if pal==0xff303009 else im,condition)
# Two of the poses share the Gorgon's head and torso. Pick the correct pose
# using a cell that only exists when her tail is raised.
p=poses[2][0];anchor=next(s for s in p if s[2]==0x58c)
for x,y,t,h,v,_ in p:
 if t not in boss_pose[0]:continue
 for pal in [0xff372a09,0xff303009]:
  cond=nearby((anchor[0]-x)*(-1 if h else 1),(anchor[1]-y)*(-1 if v else 1),anchor[2],pal,'spriteNearby')
  im=boss_pose[2][t];rule(t,pal,tint(im,gold) if pal==0xff303009 else im,'alpine&'+cond)
hero={}
ss=observed['flight']
for t,file,index,rows,cols in [(0xd6,'work/flight.png',0,1,2),(0xe2,'work/flight.png',1,1,2),(0xc2,'work/project/art/action-master.png',5,2,4),(0xca,'work/project/art/action-master.png',6,2,4)]:
 choices=[p for p in ss if min(z[2] for z in p)==t]
 ps=next((p for p in choices if p[0][3]==0),choices[0])
 hero.update(fit(ps,cell(file,index,rows,cols)))
# The actor uses separate CHR layouts for guarding, descending with a raised
# fist, and springing back into the air. The two standing poses share a sheet.
fighter_poses=json.loads(Path('work/strongman-poses.json').read_text())
fighter_sheet=Image.open('work/strongman.png').convert('RGBA')
fw,fh=fighter_sheet.size
guard=fighter_sheet.crop((0,0,fw//2,fh))
raised_fist=fighter_sheet.crop((fw//2,0,fw,fh))
jump=Image.open('work/strongman-jump.png').convert('RGBA')
# Frame dimensions are in 4x HD pixels. Match head size across poses and
# leave room beneath the boots when the jumping actor draws his legs up.
fighter_frames=[(guard,(75,120),8),(raised_fist,(84,125),3),(jump,(92,112),8)]
fighter_palettes={0xff28060f:1,0xff180f0f:.58,0xff080f0f:.27,0xff0f0f0f:0}
assert len(fighter_poses)==len(fighter_frames)
fighters={}
for index,(pose,(frame,size,top)) in enumerate(zip(fighter_poses,fighter_frames)):
 bounds=frame.getchannel('A').point(lambda a: 255 if a>=30 else 0).getbbox()
 assert bounds, 'Missing strongman pose'
 canvas=Image.new('RGBA',(96,128))
 canvas.paste(frame.crop(bounds).resize(size,Image.Resampling.LANCZOS),((96-size[0])//2,top))
 tiles_by_position={(x,y):t for x,y,t,_,_,_ in pose}
 for (x,y),t in tiles_by_position.items():
  fighters[t]=crop(canvas,4*x,4*y)
 # The lower-left HD tiles follow the adjacent NES leg tiles in either direction.
 for row,y in enumerate((16,24)):
  anchor=tiles_by_position[8,y]
  extra=0x4000+2*index+row
  for pal in fighter_palettes:
   header.append(f'<addition>{anchor:04X},{pal:08X},-8,0,{extra:04X},{pal:08X}')
  fighters[extra]=crop(canvas,0,4*y)
for t,im in fighters.items():
 for pal,light in fighter_palettes.items():
  rule(t,pal,im,brightness=light)

# Both equipment banks use the same worn mask. Its PPU palette changes with
# Karnov's body; use the matching metal finish for every equivalent black entry.
bronze=[(28,15,12),(98,45,19),(177,95,36),(234,167,78),(255,234,171)]
mask_keys=set()
player_palettes=sorted(p for (t,p) in k if t==0x42 and p>>8 in (0xff2816,0xff101c))
for i in range(4):
 blue_mask=get(0x32a+i,0xff101c0f)
 warm_mask=tint(blue_mask,bronze)
 for t in (0x32a+i,0x66a+i):
  for p in player_palettes:
   rule(t,p,warm_mask if p>>8==0xff2816 else blue_mask)
   mask_keys.add((t,p))
  for p,im,light in ((0xff000c0f,blue_mask,.4),(0xff18060f,warm_mask,.58),(0xff080f0f,warm_mask,.28),(0xff0f0f0f,warm_mask,0)):
   rule(t,p,im,brightness=light)
   mask_keys.add((t,p))
for t,p in sorted(skeys):
 if (t,p) in mask_keys or (t in fighters and p in fighter_palettes):continue
 if t in volcano_warnings and p==0xff0f2616:continue
 if t in boss_tiles:
  im=boss_tiles[t]
  if p==0xff303009:im=tint(im,gold)
  if p in (0xff0f0f0f,0xff070f0f,0xff170a0f,0xff271a0f):
   im=ImageEnhance.Brightness(im).enhance({0xff0f0f0f:0,0xff070f0f:.2,0xff170a0f:.48,0xff271a0f:.75}[p])
  rule(t,p,im,'alpine');continue
 if t in hero:
  im=hero[t]
  if p in (0xff101c0f,0xff000c0f):im=tint(im,cool)
  if p==0xff000c0f:im=ImageEnhance.Brightness(im).enhance(.4)
  rule(t,p,im,'alpine');continue
 if p==0xff202616 and t in (0x3f8,0x3f9,0x3fa,0x3fb,0x3fc,0x3fd,0x5f8,0x5f9,0x5fa,0x5fb):
  rule(t,p,get(t,0xff201000),'alpine');continue
 if (t,p) in k:continue
 if not tiles[t].any():rule(t,p,empty,'alpine');continue
 # Reuse registered art from an identical CHR copy or another observed palette.
 same=[v for v in (t,t+0x340,t-0x340) if 0<=v<0x800 and np.array_equal(tiles[t],tiles[v])]
 picked=None
 for v in same:
  for pp in (p,0xff28160f,0xff101c0f,0xff28060f,0xff2a160f,0xff10000f):
   if (v,pp) in k:picked=get(v,pp);break
  if picked is not None:break
 if picked is None and 0x5de<=t<=0x5f5:
  # Filled in as a complete attack or impact pose below.
  continue
 if picked is not None:
  if p==0xff0f0f0f:picked=tint(picked,black)
  elif p==0xff101c0f:picked=tint(picked,cool)
  rule(t,p,picked,'alpine')
# Flame fragments and the boss's red volleys use the same painted effects as Karnov.
spell=observed['spell'];effects={}
for p in spell:
 if min(z[2] for z in p)>=0x5ee:im=cell('work/project/art/impact-master.png',0,2,4)
 else:im=cell('work/project/art/impact-master.png',2,2,4)
 for t,a in fit(p,im).items():effects.setdefault(t,a)
for t,p in sorted(skeys):
 if t in volcano_warnings and p==0xff0f2616:continue
 if t in effects and (t,p) not in k:rule(t,p,effects[t],'alpine')
# The original middle climbing frame has both hands at shoulder height.
# Reuse the approved rear-facing art with both elbows down for this handover.
climber=cell('work/project/art/action-master.png',3,2,4)
w,h=climber.size;patch=ImageOps.mirror(climber)
base=np.asarray(climber).copy();other=np.asarray(patch)
yy,xx=np.mgrid[:h,:w];use=(xx<w//2)&(yy<h*.63);base[use]=other[use]
neutral=Image.fromarray(base);neutral=neutral.crop(neutral.getbbox())
for t,im in fit(observed['climb'],neutral).items():
 for pal in (0xff28160f,0xff101c0f):rule(t,pal,tint(im,cool) if pal==0xff101c0f else im,'firstStage')
# Keep the center of each deployed ladder transparent. Small ferrules and
# rounded rung ends pick out the rails against the similarly colored brick wall.
rail=Image.new('RGBA',(64,32))
rd=ImageDraw.Draw(rail)
for x in (5,53):
 rd.rectangle((x,0,x+5,31),fill='#35261e')
 rd.rectangle((x+1,0,x+4,31),fill='#ad743e')
 rd.line((x+1,0,x+1,31),fill='#edc484')
 rd.line((x+4,0,x+4,31),fill='#835027')
rd.rounded_rectangle((7,14,56,20),radius=2,fill='#38271e')
rd.rounded_rectangle((8,14,55,18),radius=1,fill='#c48a4e')
rd.line((10,14,53,14),fill='#f2d09c')
for x in (7,55):
 rd.rectangle((x-2,13,x+2,19),fill='#70523a')
 rd.line((x-2,13,x+2,13),fill='#d7bd86')
 rd.point((x,15),fill='#e0ceac')
for i in range(2):
 for pal in (0x0f122202,0x0f122605):rule(0x9be+i,pal,crop(rail,32*i,0),'firstStage')
# The town canal uses separate cells for the dark mouth of the arch and the open water.
# Sample a continuous travelling wave field, with exact wrapped horizontal joins.
for phase in range(8):defs.append(f'<condition>water{phase},frameRange,64,{phase*8}')
def water(t,phase):
 y,x=np.mgrid[0:32,0:32].astype('f4');y+=(0 if t==0x96b else 32 if t==0x97b else 64)
 a=2*np.pi*(x/32-phase/8);depth=np.clip((y-5)/61,0,1)
 ridge=7.5+2*np.sin(a)+.8*np.sin(2*a+.7)
 l=.5+.5*np.sin(y*.37+1.8*np.sin(a+y*.032))
 body=np.array([15,39,61])+depth[...,None]*np.array([7,37,50])+l[...,None]*[3,8,10]
 foam=np.exp(-((y-ridge)/1.4)**2)+.46*np.maximum(0,np.cos(a+y*.073))**5*np.exp(-((np.mod(y+2.1*np.sin(a),12)-6)/1.35)**2)
 rgb=body+foam[...,None]*[80,126,132]
 if t!=0x96c:rgb=np.where((y<ridge-1.8)[...,None],[12,23,33],rgb)
 else:
  longwave=.5+.5*np.cos(y*.36+1.1*np.sin(a))
  rgb=body+longwave[...,None]**5*[5,11,14]
 return Image.fromarray(np.uint8(np.clip(rgb,0,255))).convert('RGBA')
def under_arch(t,phase,slot):
 y,x=np.mgrid[:32,:32].astype('f4');x+=slot*32;y+=32 if t==0x97b else 0
 angle=phase*np.pi/4
 surface=7.2+1.3*np.sin(x*.033-angle)+.7*np.sin(x*.092+angle)
 depth=np.clip((y-5)/65,0,1);sun=np.sin(np.pi*(x+.5)/256)**.75
 wiggle=2.8*np.sin(x*.038+.6*angle+y*.025)+1.4*np.sin(x*.09-angle)
 glint=np.maximum(0,np.cos((y+wiggle)*.43-angle))**8
 ends=np.maximum(0,np.sin(x*.059+y*.044-angle))**3
 light=glint*(.25+.75*ends)*(.35+.65*sun)
 line=np.exp(-((y-surface)/1.25)**2)
 rgb=np.array([13.,32.,51.])+depth[...,None]*[9,44,59]+sun[...,None]*[2,7,10]+light[...,None]*[27,47,51]+line[...,None]*[45,83,87]
 rgb=np.where((y<surface-1.9)[...,None],[12,23,33],rgb)
 return Image.fromarray(np.uint8(np.clip(rgb,0,255))).convert('RGBA')
# Continue the painted arch down to the surface. The default town void is
# lighter than the top half of the arch and otherwise forms a flat rectangle.
for distance in (1,2):
 y,x=np.mgrid[:32,:32];depth=((2-distance)*32+y)/64
 rgb=np.array([5,5,7])+depth[...,None]**2*[7,18,26]
 cave=Image.fromarray(rgb.astype('u1')).convert('RGBA')
 below=nearby(0,distance*8,0x96b,0x0f122202)
 rule(0x901,0x0f0f1000,cave,'firstStage&'+below)
for t,edge in ((0x96b,0x962),(0x97b,0x972)):
 for slot in range(8):
  for ph in reversed(range(8)):
   im=under_arch(t,ph,slot)
   for delta in (-slot-1,8-slot):
    ref=nearby(8*delta,0,edge,0x0f0f1000)
    rule(t,0x0f122202,im,f'firstStage&water{ph}&{ref}')
for t in (0x96b,0x97b,0x96c):
 for ph in reversed(range(8)):rule(t,0x0f122202,water(t,ph),f'firstStage&water{ph}')
 for pal,light in ((0x0f02120f,.55),(0x0f0f020f,.27),(0x0f0f0f0f,0)):
  rule(t,pal,water(t,0),'firstStage',light)
# Complete the blank gray HUD cell at the bottom of the town scene.
rule(0x9bb,0x0f0f1000,get(0x9bb,0x0f122717),'firstStage')
for start in range(0,len(bitmaps),1024):
 page=bitmaps[start:start+1024];atlas=Image.new('RGBA',(1024,((len(page)+31)//32)*32))
 for i,im in enumerate(page):atlas.paste(im,(i%32*32,i//32*32))
 name=f'alpine-tiles-{start//1024}.png';atlas.save(OUT/name);defs.insert(0,'<img>'+name)
first=next(i for i,l in enumerate(origin) if '<tile>' in l)
(OUT/'hires.txt').write_text('\n'.join(origin[:first]+defs+header+rules+reg+origin[first:])+'\n')
print('new bitmap cells',len(bitmaps),'tile rules',len(rules)+len(reg),'background and sprite key counts',len(bskeys),len(skeys))
