from shapes import *
from PIL import ImageOps,ImageEnhance
from scipy import ndimage as ndi
k=keys();atlases=[Image.open(f'work/base/tiles_{i}.png').convert('RGBA') for i in range(1,5)]
def get(t,p):
 if (t,p) not in k:return None
 i,x,y=k[t,p];return atlases[i].crop((x,y,x+32,y+32))
