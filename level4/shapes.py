from survey import *

def draw(pose):
 w=max(p[0] for p in pose)+8;h=max(p[1] for p in pose)+8;dest=Image.new('RGBA',(w,h))
 for x,y,t,mir,flip,p in pose:
  im=native(t,p)
  if mir:im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
  if flip:im=im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
  dest.alpha_composite(im,(x,y))
 return dest
