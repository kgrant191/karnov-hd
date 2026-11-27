"""Stage One sprite, interface and scenery replacements from the second replay."""
import json
import math

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps
from scipy import ndimage

SMOOTH = Image.Resampling.LANCZOS
CUBIC = Image.Resampling.BICUBIC


def split_pose(image, layout):
    result = {}
    for x, y, tile, horizontal, vertical in layout:
        section = image.crop((x*4, y*4, x*4+32, y*4+32))
        if horizontal:
            section = ImageOps.mirror(section)
        if vertical:
            section = ImageOps.flip(section)
        result[tile] = section
    return result


def charged_outline(layout, draw_pose):
    # Work on the complete bolt before cutting it into pieces. This keeps the
    # highlights continuous through the original 8-pixel sprite boundaries.
    original = draw_pose(layout).getchannel('A')
    field = np.asarray(original.resize((original.width*4, original.height*4), CUBIC)) / 255.
    glow = ndimage.gaussian_filter(field, 3.0)
    core = ndimage.gaussian_filter(field, .65)
    strength = np.maximum(core, glow*.75)
    rgb = [np.interp(core+glow*.18, [0,.17,.44,.78,1.1], ramp) for ramp in (
        [64,62,84,168,254], [82,123,189,233,255], [175,242,255,255,255])]
    return Image.fromarray(np.dstack([*rgb, np.clip(strength*320, 0, 255)]).astype('uint8'))


def sphere(size, green=False):
    w, h = size
    y, x = np.mgrid[-1:1:h*1j, -1:1:w*1j]
    radius = np.sqrt(x*x+y*y)
    z = np.sqrt(np.clip(1-radius**2,0,1))
    light = np.clip(-x*.45-y*.65+z*.7,0,1)
    shine = np.exp(-((x+.37)**2/.022 + (y+.42)**2/.045))
    stops = np.array([[15,36,24],[24,76,36],[61,126,43],[153,212,66],[242,254,161]]) if green else np.array([[60,32,42],[150,55,38],[238,103,36],[255,193,66],[255,249,170]])
    rgb = np.stack([np.interp(light, np.linspace(0,1,5), stops[:,i]) for i in range(3)],axis=-1)
    rgb += (255-rgb)*shine[:,:,None]
    return Image.fromarray(np.dstack([rgb, np.clip((1-radius)*w*.6,0,1)*255]).astype('uint8'))


def glyph(text, width, ink, font_path, solid=False):
    canvas = Image.new('RGBA',(width,32),'black' if solid else (0,0,0,0))
    face = ImageFont.truetype(str(font_path),32)
    mask = Image.new('L',(240,55))
    ImageDraw.Draw(mask).text((1,1),text,font=face,fill=255,anchor='lt')
    mask = mask.crop(mask.getbbox())
    margin = 3 if width == 32 else 2
    size = (width-margin*2, 25 if text!='×' else 18)
    mask = mask.resize(size, SMOOTH)
    x = (width-size[0])//2
    y = (32-size[1])//2
    shade = Image.new('RGBA',size,ink[1]); shade.putalpha(mask)
    canvas.alpha_composite(shade,(x,y+2))
    # Warm top edges and a shaded lower rim keep small labels legible at 1x.
    grad = np.linspace(ink[0], ink[1], size[1])[:,None,:]
    rgb = np.broadcast_to(grad,(size[1],size[0],3)).astype(np.uint8)
    canvas.alpha_composite(Image.fromarray(np.dstack([rgb,np.asarray(mask)])),(x,y))
    return canvas


def finish_stage(root, keys, tiles, palette, sheet, painted_pose, draw_pose, enemies,
                 boss, blank, variant, cut, colorize, architecture, fill_prop):
    poses = json.loads((root/'data/effects.json').read_text())
    fx = {}
    impacts = sheet('impact')
    for group, art in [('blast',impacts[:4]),('burst',impacts[4:])]:
        for layout, sprite in zip(poses[group],art):
            fx.update(painted_pose(layout,sprite))
    fx.update(painted_pose(poses['shot'][0],sphere((64,64))))
    fx.update(painted_pose(poses['boss'][1],sphere((64,64),green=True)))
    ring = Image.new('RGBA',(64,64))
    ink = ImageDraw.Draw(ring)
    for i in range(8):
        angle = i*math.pi/4
        x,y = round(32+26*math.cos(angle)),round(32+26*math.sin(angle))
        ink.polygon([(x,y-4),(x+3,y),(x,y+4),(x-3,y)], fill='#ffca67')
        ink.point((x,y-1),fill='#fffae4')
    fx.update(painted_pose(poses['dots'][0],ring))
    for group in ('bolt','appear'):
        for layout in poses[group]:
            for tile,image in split_pose(charged_outline(layout,draw_pose),layout).items():
                fx.setdefault(tile,image)
    rock = enemies[3].rotate(-56,CUBIC,expand=True)
    rock = rock.crop(rock.getbbox())
    alternate_rock = painted_pose(poses['round'][0],rock)

    # The near arm drops down as the boss releases a shot. Only the eight
    # switched cells may move. Shared head and leg cells stay pixel-identical.
    normal_layout = poses['boss'][0]
    normal = Image.new('RGBA',(128,256))
    for x,y,t,h,v in normal_layout:
        tile = boss[t]
        if h: tile=ImageOps.mirror(tile)
        if v: tile=ImageOps.flip(tile)
        normal.alpha_composite(tile,(4*x,4*y))
    array = np.asarray(normal)
    y,x = np.indices(array.shape[:2],dtype=float)
    influence = np.exp(-((x-95)/21)**2-((y-115)/32)**2)
    influence *= np.clip((x-64)/12,0,1)*np.clip((y-64)/12,0,1)*np.clip((192-y)/16,0,1)
    coords = [y-12*influence,x-7*influence]
    shifted = Image.fromarray(np.stack([ndimage.map_coordinates(array[:,:,i],coords,order=1,mode='nearest') for i in range(4)],axis=-1))
    boss.update({t:im for t,im in split_pose(shifted,poses['boss'][4]).items() if 0x2b2<=t<=0x2b9})

    gray = bytes.fromhex('0F0F1000'); sand = bytes.fromhex('0F122717')
    sky = bytes.fromhex('0F122202'); plaster = bytes.fromhex('0F371020')
    mats = Image.open(root/'art/ruins-materials.png').convert('RGB')
    hw,hh=mats.width//2,mats.height//2
    bark,slate,chip,trim = [mats.crop((i%2*hw,i//2*hh,(i%2+1)*hw,(i//2+1)*hh)) for i in range(4)]
    bark = np.asarray(bark.resize((128,128),SMOOTH),float)
    slate = np.asarray(slate.resize((96,96),SMOOTH),float).mean(2)
    tiled_slate = np.concatenate([slate,slate[:,::-1]],axis=1)
    tiled_slate = np.concatenate([tiled_slate,tiled_slate[::-1]],axis=0)
    yy,xx = np.indices((32,32))
    material = {}
    trunk_x = {0x911:1,0x912:2,0x913:2,0x914:2,0x915:0,0x916:1,0x917:2,0x918:3,
               0x919:2,0x91a:2,0x91b:1,0x91c:2,0x91d:0,0x91e:1,0x91f:2,0x920:1}
    for t,column in trunk_x.items():
        u = column*32+xx
        row = np.abs((yy+16)%32-16)
        if 0x915<=t<=0x918:
            u = np.clip(64+(u-64)*(1-.32*yy/31),0,127).astype(int)
        # A narrow vertical sample lets the repeating shaft meet cleanly.
        use = bark[(row//3+49)%128,u]
        broad = bark[52,u]
        use = .52*use+.48*broad
        use = .70*use+.30*np.array([164,117,72])
        light = (.67+.33*np.cos((u-55)*.028)).clip(.48,1.05)
        # CHR color 1 is the sky, so the painted trunk has the game's outline.
        mask = Image.fromarray((tiles[t]!=1).astype(np.uint8)*255).resize((32,32),CUBIC)
        shape = np.asarray(mask)/255.
        rim = (np.roll(shape,1,axis=1)-shape)*20
        wood = np.clip(use*light[:,:,None]+rim[:,:,None],0,255)
        material[t,sand] = Image.fromarray(np.dstack([wood,np.asarray(mask)]).astype(np.uint8))

    def section(image, layout, pal):
        for y,row in enumerate(layout):
            for x,t in enumerate(row):
                material.setdefault((t,pal),cut(image,32*x,32*y))
    chip = chip.resize((64,32),SMOOTH)
    # Blend the edges of the plaster break into the same field color as v0.1.0.
    rgb = np.array(chip,float)
    fade = np.minimum(np.minimum(xx[:, :1]*0+np.arange(64),63-np.arange(64)),np.minimum(yy[:,:1],31-yy[:,:1]))
    blend = (np.clip(fade/7,0,1)*.8)[:,:,None]
    chipped = Image.fromarray((rgb*blend+np.array([213,193,156])*(1-blend)).astype('uint8')).convert('RGBA')
    section(chipped,[[0x976,0x966]],plaster)
    # All intact plaster tiles share a border color, even when the game
    # alternates the two CHR tiles across a wide sunlit wall.
    edge = np.clip(np.minimum(np.minimum(xx,31-xx),np.minimum(yy,31-yy))/8,0,1)
    plaster_base = np.array([217,200,164])
    for t,off in [(0x903,2),(0x97f,23)]:
        grain = (tiled_slate[yy+off,xx+off]-96)*.11*edge
        material[t,plaster] = Image.fromarray(np.clip(plaster_base+grain[:,:,None],0,255).astype('uint8')).convert('RGBA')
    # The original alternating dark triangles form the vertical building
    # corner. Rebuild it as a narrow course of dressed sandstone quoins.
    trim_face = Image.new('RGBA',(32,32),tuple(plaster_base.tolist())+(255,))
    dr=ImageDraw.Draw(trim_face)
    dr.polygon([(12,0),(31,0),(31,31),(3,31),(3,8)],fill='#aa9170')
    dr.polygon([(12,1),(30,1),(30,27),(5,27),(5,9)],fill='#c2a785')
    dr.line([(4,10),(12,2),(30,2)],fill='#efdfb7',width=2)
    dr.line((9,30,31,30),fill='#786856',width=2)
    material[0x977,plaster]=trim_face
    material[0x965,plaster]=ImageOps.mirror(trim_face)
    brass = trim.crop((0,round(hh*.36),hw,round(hh*.72))).resize((64,32),SMOOTH)
    section(brass.convert('RGBA'),[[0x906,0x907]],sand)

    # Shuttered windows in the pale building have their own tile family.
    shutter=Image.new('RGBA',(64,128),'#dac9a4')
    d=ImageDraw.Draw(shutter)
    d.rectangle((3,1,60,127),fill='#60462f',outline='#bba27b',width=3)
    d.rectangle((8,5,55,120),fill='#282629',outline='#efca88',width=2)
    for sx in (11,33):
        d.rectangle((sx,9,sx+18,117),fill='#624431',outline='#b28750',width=2)
        for ystep in range(14,115,8):
            d.polygon([(sx+2,ystep),(sx+16,ystep),(sx+15,ystep+4),(sx+2,ystep+5)],fill='#9f7042')
            d.line((sx+3,ystep,sx+15,ystep),fill='#d4a66b')
    d.line((1,124,62,124),fill='#f3d59e',width=3)
    section(shutter,[[0x944,0x945],[0x946,0x947],[0x946,0x947],[0x956,0x957]],sand)
    # Old fortress shutters are in deep stone recesses.
    recess=fill_prop(architecture[3],(64,128),(86,90,99,255))
    section(recess,[[0x942,0x943],[0x954,0x955],[0x954,0x955],[0x952,0x953]],gray)

    # Large stone blocks have separately addressable ends and an arbitrarily
    # repeated center. Horizontal courses meet at the collision boundary.
    for t in [0x960,0x961,0x962,0x970,0x971,0x972]:
        col=(t&15);row=0 if t<0x970 else 1
        u=(xx+col*32);v=yy+row*32
        detail=(tiled_slate[v,u]-90)*.64
        light=detail+np.where(v<3,38-v*7,0)+np.where(v>58,-(v-58)*8,0)
        if col==0: light+=np.where(xx<3,21-xx*5,0)
        if col==2: light-=np.where(xx>27,(xx-27)*7,0)
        arr = np.clip(np.array([102,107,116])+light[:,:,None],0,255).astype(np.uint8)
        block=Image.fromarray(arr).convert('RGBA')
        if col==2:ImageDraw.Draw(block).line((31,0,31,31),fill='#38383e')
        material[t,gray]=block
    # The fractured blocks and chipped corners retain their distinct silhouettes.
    for t in [*range(0x921,0x939),0x963,0x964,0x973,0x974,0x967,0x968,0x977,0x978,0x969,0x96a,0x979,0x97a]:
        colors=np.array([[42,43,53],[60,61,69],[133,133,136],[107,110,119]],np.uint8)
        base = np.asarray(Image.fromarray(colors[tiles[t]]).resize((32,32),CUBIC),float)
        detail = (tiled_slate[yy+(t%3)*32,xx+(t%5)*32]-90)*.63
        material[t,gray] = Image.fromarray(np.clip(base+detail[:,:,None],0,255).astype('uint8')).convert('RGBA')
    # The circular boss in the inset block spans four cells.
    fitting=Image.new('RGBA',(64,64),'#565d65');fd=ImageDraw.Draw(fitting)
    fd.rounded_rectangle((1,1,62,62),radius=4,fill='#707981',outline='#363c46',width=3)
    for y0 in (11,49):
        fd.line((2,y0,61,y0),fill='#444b52',width=4)
        fd.line((2,y0+2,61,y0+2),fill='#a0a1a0')
    for radius,ink in [(24,'#313841'),(21,'#92979a'),(18,'#555d66'),(15,'#363d44'),(12,'#717981')]:
        fd.ellipse((32-radius,32-radius,32+radius,32+radius),fill=ink)
    fd.arc((11,11,53,53),185,305,fill='#c4c5c0',width=2)
    for a in (9,53):
        for b in (7,55):
            fd.ellipse((a-2,b-2,a+2,b+2),fill='#b0afaa',outline='#373b42')
    for iy,ids in enumerate([[0x963,0x964],[0x973,0x974]]):
        for ix,t in enumerate(ids):material[t,gray]=cut(fitting,ix*32,iy*32)
    # Smooth cut stone around the windows and doorway replaces the NES dither.
    for t in [0x940,0x941,0x950,0x951,0x96d,0x96e,0x97e,0x96f,0x97d,0x903,0x97f]:
        detail=(slate[yy,xx]-90)
        if t in (0x96d,0x96e):
            fac=(xx if t==0x96d else 31-xx)/31
            value=68+fac*29+detail*.27
        elif t in (0x940,0x941,0x950,0x951):
            diagonal=(xx if t in (0x940,0x950) else 31-xx)-(yy if t in (0x940,0x941) else 31-yy)
            value=np.where(diagonal<0,87,102)+detail*.25
        else:
            value={0x97d:101,0x97e:122,0x96f:73,0x903:111,0x97f:108}[t]+detail*.28
        a=np.clip(value[:,:,None]+np.array([-2,2,8]),0,255).astype('uint8')
        material[t,gray]=Image.fromarray(a).convert('RGBA')
    for t in (0x958,0x959,0x905):
        block=Image.new('RGBA',(32,32),'#253450')
        d=ImageDraw.Draw(block)
        for j,y0 in enumerate([0,16]):
            for x0 in range(-32+(j%2)*16,32,32):
                d.rectangle((x0+1,y0+1,x0+30,y0+14),fill='#515e7d')
                d.line((x0+2,y0+2,x0+29,y0+2),fill='#8b9eb3')
                d.line((x0+2,y0+13,x0+29,y0+13),fill='#3c465e')
        material[t,sky]=block

    font=root/'fonts/DejaVuSerif-Bold.ttf'
    mono=root/'fonts/DejaVuSansMono-Bold.ttf'
    gold=((255,227,155),(185,129,63)); silver=((250,247,227),(178,187,193))
    white=bytes.fromhex('0F202020')
    letters = {0x572+i:s for i,s in enumerate('NEXTSAGHICOR×')}
    status_letters={0x5f7:'R',0x5f9:'E',0x5fb:'A',0x5fd:'D',0x5ff:'Y',0x3f9:'P',0x3fb:'U',0x3fd:'S'}
    slot=Image.new('RGBA',(64,64),'#19171c'); d=ImageDraw.Draw(slot)
    d.rounded_rectangle((1,1,62,62),radius=5,outline='#b78c50',width=3)
    d.rounded_rectangle((5,5,58,58),radius=2,outline='#4e3a2b',width=2)
    section(slot,[[0x9b7,0x9b5],[0x9bc,0x9b6]],sand)
    section(glyph('TIME',96,gold,mono,True),[[0x9b9,0x9ba,0x9b4]],sand)
    for t,ch in letters.items():
        material[t,white]=glyph(ch,32,silver,font,True)
    for i in range(10):
        for p,ink in [(sand,gold),(white,silver)]:
            material[0x9a4+i,p]=glyph(str(i),32,ink,mono,True)

    result={}
    for t,phex in keys:
        p=bytes.fromhex(phex)
        if (t,p) in material:
            result[t,p]=material[t,p]
            continue
        if p[0]!=255:
            # Follow the game's fade and preserve uniform black and white flash frames.
            if (t,sand) in material and p in [bytes.fromhex('0F021707'),bytes.fromhex('0F0F070F')]:
                result[t,p]=ImageEnhance.Brightness(material[t,sand]).enhance(.54 if p[1]==2 else .23)
            continue
        if t in status_letters and p[1]!=15:
            result[t,p]=glyph(status_letters[t],32,gold if p[1]==0x37 else silver,font)
        elif t in alternate_rock:
            result[t,p]=variant(alternate_rock[t],p,bytes.fromhex('FF10000F'),'monk')
        elif t in fx:
            im=fx[t]
            if p[1:]==bytes([15]*3):
                im=Image.new('RGBA',im.size);im.putalpha(fx[t].getchannel('A'))
            elif 0x2ba<=t<=0x2bb:
                im=variant(im,p,bytes.fromhex('FF291909'),'boss')
            elif t in (0x30f,0x329) and p[1]==0x10:
                im=colorize(im,['14263f','23566c','44a8b9','aff9fa','fffef3'])
            result[t,p]=im
    return result
