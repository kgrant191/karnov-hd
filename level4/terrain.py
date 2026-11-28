"""Render the two decks of the Stage 4 level directly from the original metatile map."""
from world import layout,PRG
from survey import tiles
from pathlib import Path
import numpy as np
from PIL import Image,ImageFilter
from scipy import ndimage as ndi

def pixels(tilemap):
 return tiles[0xb00+tilemap.astype(int)].transpose(0,2,1,3).reshape(tilemap.shape[0]*8,tilemap.shape[1]*8)
def material(sheet,box):
 return np.asarray(sheet.crop(box).resize((512,512),Image.Resampling.LANCZOS)).astype('f4')
def render():
 blocks,characters=layout()
 palmap={int(k):v for k,v in __import__('json').loads(Path('work/palmap.json').read_text()).items()}
 # Unseen object cells have the same strata as the adjoining cave and ridge.
 ids=np.vectorize(lambda k:palmap.get(k,0x0f180609 if k in (0x39,0x3b,0x3c) else 0x0f312919 if k in (0x24,0x25) else 0x0f312111))(blocks)
 mat=np.where(ids==0x0f180609,2,np.where(ids==0x0f312919,1,0)).repeat(16,0).repeat(16,1)
 bits=pixels(characters)
 # Built-in ladders are separate art. Give their open rungs an actual recess.
 ladder=(blocks==0x27).repeat(16,0).repeat(16,1)
 skycolor=(bits==1)&(mat!=2)&~ladder
 blank=(characters==0).repeat(8,0).repeat(8,1)&skycolor
 labels,num=ndi.label(skycolor);sky=np.isin(labels,np.unique(labels[blank])) if blank.any() else blank
 alpha=~sky;dist=ndi.distance_transform_edt(alpha)-ndi.distance_transform_edt(~alpha)
 # Identify the top edge of the actual collision silhouette for fresh snow.
 snow=np.zeros(bits.shape,dtype='f4')
 for delta in range(1,8):
  prev=np.roll(sky,delta,0);prev[:delta]=False
  snow=np.maximum(snow,prev*(1-delta/8.)**1.15)
 sheet=Image.open('work/stone.png').convert('RGB');w,h=sheet.size
 mats=[material(sheet,(3,3,w//2-2,h//2-2)),material(sheet,(w//2+2,3,w-3,h//2-2)),material(sheet,(3,h//2+2,w//2-2,h-2)),material(sheet,(w//2+2,h//2+2,w-2,h-2))]
 relief=ndi.gaussian_filter(np.array([-.44,.36,.15,-.12],dtype='f4')[bits],.76)
 # Paint in strips using absolute world coordinates. Neighboring files overlap
 # by one complete NES screen, so turning back across a page never swaps art.
 out=Path('work/maps');out.mkdir(exist_ok=True)
 worldwidth=bits.shape[1]
 def stripe(a,b):
  def up(f,method=Image.Resampling.BICUBIC):
   return np.asarray(Image.fromarray(f[:,a:b].astype('f4')).resize(((b-a)*4,1536),method))
  x=np.arange(a*4,b*4,dtype='f4')[None,:];y=np.arange(1536,dtype='f4')[:,None]
  def sample(image,scale,offset):
   u=x*scale+offset+11*np.sin(y*.007)+13*np.sin(x*.0027+y*.005)
   v=y*scale+offset*.7+11*np.sin(x*.0053)+7*np.sin(x*.014+y*.006)
   def mirror(i):return (511-np.abs(np.mod(i.astype('i4'),1022)-511))
   return image[mirror(v),mirror(u)]
  m=up(mat,Image.Resampling.NEAREST);shade=up(relief);edge=np.clip(up(snow)*1.45,0,1)
  ice=sample(mats[0],1.22,79)*(.9+shade[...,None]*.72)
  frosted=sample(mats[1],.92,108)
  ice=ice*(1-edge[...,None])+frosted*edge[...,None]
  green=sample(mats[2],.96,152)*np.array([.76,.98,.76],dtype='f4')*(1+shade[...,None]*.38)
  # Keep the cave visually behind both Karnov and pale green Gorgon.
  cave=(sample(mats[3],1.1,21)*.69+sample(mats[2],.68,63)*.31)*(.53+shade[...,None]*.25)
  cave+=np.array([4,9,14],dtype='f4')
  color=np.where((m==0)[...,None],ice,np.where((m==1)[...,None],green,cave))
  al=np.clip(up(dist)*1.2+.5,0,1)*255
  well=up(ladder,Image.Resampling.NEAREST)>0
  color=np.where(well[...,None],(cave*.68+[1,4,8]),color)
  return Image.fromarray(np.dstack((np.uint8(np.clip(color,0,255)),al.astype('u1'))))
 strips=[stripe(a,min(a+256,worldwidth)) for a in range(0,worldwidth,256)]
 for n,strip in enumerate(strips):
  # $2005 and the upper nametable address can contribute up to 480 NES pixels.
  canvas=Image.new('RGBA',(2048,2688));canvas.paste(strip,(0,1152))
  if n+1<len(strips):canvas.paste(strips[n+1],(1024,1152))
  alphaimg=canvas.getchannel('A')
  # An indexed atlas keeps the ten adjacent-screen views small on disk.
  masked=canvas.convert('RGB')
  pal=masked.crop((0,1152,2048,2688)).quantize(colors=245,method=Image.Quantize.MEDIANCUT)
  indexed=masked.quantize(palette=pal,dither=Image.Dither.NONE)
  palette=indexed.getpalette();indexed.putpalette(palette+[0]*(768-len(palette)))
  indexed.paste(255,mask=alphaimg.point(lambda v:255 if v<120 else 0));indexed.save(out/f'alpine-{n}.png',transparency=255,compress_level=6)
if __name__=='__main__':render()
