"""Build the Stage 1 masonry, scrolling windows, boot and bomb artwork."""
import json
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance
from scipy import ndimage

SMOOTH = Image.Resampling.LANCZOS
GRAY = bytes.fromhex('0F0F1000')
PLASTER = bytes.fromhex('0F371020')
SAND = bytes.fromhex('0F122717')
SKY = bytes.fromhex('0F122202')


def quadrants(image):
    w,h=image.size
    return [image.crop((c*w//2,r*h//2,(c+1)*w//2,(r+1)*h//2)) for r in range(2) for c in range(2)]


def section(image, x, y):
    return image.crop((32*x,32*y,32*(x+1),32*(y+1)))


def fit_center(canvas, art, box):
    x0,y0,x1,y1 = box
    ratio = min((x1-x0)/art.width,(y1-y0)/art.height)
    scaled = art.resize((max(1,round(art.width*ratio)),max(1,round(art.height*ratio))),SMOOTH)
    canvas.alpha_composite(scaled,(x0+(x1-x0-scaled.width)//2,y0+(y1-y0-scaled.height)//2))


def periodic_surface(original, size, color, detail):
    """Remove boundary drift without reflecting the grain or producing diamonds."""
    w,h=size
    a=np.asarray(original.convert('L').resize((w,h),SMOOTH),dtype=float)
    # Periodic-plus-smooth decomposition removes the step between opposite
    # edges while preserving the orientation of chisel marks and plaster grain.
    boundary=np.zeros_like(a)
    boundary[0,:]=a[-1,:]-a[0,:]
    boundary[-1,:]=-boundary[0,:]
    boundary[:,0]+=a[:,-1]-a[:,0]
    boundary[:,-1]-=a[:,-1]-a[:,0]
    wy,wx=np.mgrid[:h,:w]
    lap=2*np.cos(2*np.pi*wx/w)+2*np.cos(2*np.pi*wy/h)-4
    lap[0,0]=1
    smooth=np.fft.fft2(boundary)/lap;smooth[0,0]=0
    a=a-np.fft.ifft2(smooth).real
    a-=a.mean()
    # Repeated NES cells should read as a material field from a distance.
    a-=.72*ndimage.gaussian_filter(a, min(w,h)/7, mode='wrap')
    a*=detail
    return Image.fromarray(np.clip(a[:,:,None]+np.array(color),0,255).astype('uint8')).convert('RGBA')


def apply_revision(root, keys, drawpose, sheet, keycut, gothic, previous, nearby):
    materials={}
    book=Image.open(root/'art/town-stone-master.png').convert('RGB')
    lime, shutter, ashlar, arch = quadrants(book)
    lime=lime.crop((12,12,lime.width-12,lime.height-12))
    plaster_face=periodic_surface(lime,(32,32),(216,197,161),.39)
    worn_face=periodic_surface(lime.transpose(Image.Transpose.FLIP_LEFT_RIGHT),(32,32),(215,196,160),.36)
    for t in (0x903,0x97f,0x976,0x966):
        materials[t,PLASTER] = worn_face if t in (0x976,0x966) else plaster_face
    for t in (0x965,0x977):
        # Vertical corner courses can repeat whenever the building extends.
        stone=periodic_surface(ashlar.crop((20,25,200,120)),(32,32),(181,158,121),.50)
        d=ImageDraw.Draw(stone)
        d.line((0,0,31,0),fill='#ded0ae',width=2)
        d.line((0,30,31,30),fill='#95816b',width=2)
        d.line((1,2,1,29),fill='#d1ba93',width=2)
        materials[t,PLASTER]=stone

    def window(art, background, tile_rows, pal, middle=None):
        panel=Image.new('RGBA',(64,128))
        for y in range(4):
            for x in (0,1):panel.paste(background,(32*x,32*y))
        # Paint every cell, including corners, so the NES colors cannot show through.
        framed=art.resize((62,126),SMOOTH)
        panel.alpha_composite(framed,(1,1))
        for row,tids in enumerate(tile_rows):
            band=row if row!=1 or middle is None else middle
            for x,t in enumerate(tids):
                materials[t,pal]=section(panel,x,band)

    # The nametable repeats the two middle cells vertically. The same crop
    # serves both middle rows, with no dependency on a neighbor leaving view.
    # Exclude the atlas divider and isolate the assembled window; otherwise a
    # one-pixel sheet border changes the fitted width of the frame.
    shutter_art=keycut(shutter.crop((9,9,shutter.width-9,shutter.height-9)))
    alpha=np.asarray(shutter_art.getchannel('A'))>127
    labels,count=ndimage.label(alpha)
    if count:
        sizes=np.bincount(labels.ravel());sizes[0]=0
        shutter_art.putalpha(Image.fromarray((labels==sizes.argmax()).astype('uint8')*255))
        shutter_art=shutter_art.crop(shutter_art.getbbox())
    window(shutter_art,plaster_face,[(0x944,0x945),(0x946,0x947),(),(0x956,0x957)],SAND)
    face=ashlar.crop((int(ashlar.width*.12),int(ashlar.height*.10),int(ashlar.width*.46),int(ashlar.height*.28)))
    stone_wall=periodic_surface(face,(32,32),(98,102,109),.64)
    for p,bg in [(PLASTER,plaster_face),(GRAY,stone_wall)]:
        window(gothic,bg,[(0x93e,0x93f),(0x94e,0x94f),(),(0x95e,0x95f)],p)
    window(gothic,stone_wall,[(0x942,0x943),(0x954,0x955),(),(0x952,0x953)],GRAY)
    nearby[:]=[rule for rule in nearby if not(rule[0] in (0x94e,0x94f) and rule[1] in (int.from_bytes(GRAY,'big'),int.from_bytes(PLASTER,'big')))]

    # Structural cells on the gray building originally used dots or diagonal
    # hatching. Make each material complete across the full cell.
    for t in (0x903,0x97c,0x97d,0x97f):
        materials[t,GRAY]=stone_wall
    for t,light in [(0x96f,72),(0x97e,116),(0x96d,90),(0x96e,90)]:
        materials[t,GRAY]=periodic_surface(face,(32,32),(light-3,light,light+6),.52)
    for t in (0x940,0x941,0x950,0x951):
        materials[t,GRAY]=periodic_surface(face,(32,32),(103,106,112),.52)
    vent=stone_wall.copy();d=ImageDraw.Draw(vent)
    d.rounded_rectangle((8,4,24,29),radius=7,fill='#282c35',outline='#b3b0a5',width=2)
    for x in (13,18):d.line((x,10,x,27),fill='#73777c',width=2)
    materials[0x90f,GRAY]=vent

    def row_tiles(master, row, ids, pal=GRAY):
        for x,t in enumerate(ids):materials[t,pal]=section(master,x,row)

    # The façade uses separate tiles for the plain block faces and the
    # projecting mouldings. Both can repeat for several courses.
    pier=periodic_surface(face,(64,32),(110,113,120),.68)
    d=ImageDraw.Draw(pier)
    d.line((0,0,0,31),fill='#757980',width=2)
    d.line((62,0,62,31),fill='#4c515b',width=3)
    row_tiles(pier,0,[0x949,0x948])
    for upper,ids in [(True,[0x969,0x96a]),(False,[0x979,0x97a])]:
        piece=periodic_surface(face,(64,32),(114,116,121),.55)
        d=ImageDraw.Draw(piece)
        bands=[(0,2,'#53555b'),(3,5,'#adb0ad'),(6,9,'#8a8c8b'),(10,12,'#656a71')] if upper else [(21,23,'#adaea7'),(24,26,'#85898c'),(27,31,'#525760')]
        for y0,y1,col in bands:d.rectangle((0,y0,63,y1),fill=col)
        d.line((62,1,62,30),fill='#5a5e64',width=2)
        row_tiles(piece,0,ids)
    for row,ids in [(0,[0x960,0x961,0x962]),(1,[0x970,0x971,0x972])]:
        masonry=periodic_surface(face,(96,64),(110,114,121),.83)
        d=ImageDraw.Draw(masonry)
        d.line((0,1,95,1),fill='#a8aaa6',width=3)
        d.line((1,2,1,61),fill='#959896',width=2)
        d.line((94,1,94,62),fill='#494d53',width=3)
        d.line((0,62,95,62),fill='#4c5058',width=3)
        row_tiles(masonry,row,ids)

    # Under the walkway, the two façade tiles appear in the opposite order.
    # Identify each half by the stone cap above it, even at a scrolling edge.
    shaft = periodic_surface(face, (64, 64), (110, 114, 121), .72)
    bevel = ImageDraw.Draw(shaft)
    bevel.line((1, 0, 1, 63), fill='#959896', width=2)
    bevel.line((62, 0, 62, 63), fill='#494d53', width=3)
    gray_palette = int.from_bytes(GRAY, 'big')
    for col, (tile, cap) in enumerate(((0x948, 0x960), (0x949, 0x962))):
        for row in (0, 1):
            nearby.append((tile, gray_palette, section(shaft, col, row),
                           0, -8 * (row + 1), cap, gray_palette))

    for row,ids in [(0,[0x967,0x968]),(1,[0x977,0x978])]:
        inset=periodic_surface(face,(64,64),(85,90,99),.62)
        d=ImageDraw.Draw(inset)
        d.rounded_rectangle((3,2,60,61),radius=6,outline='#484d56',width=3)
        d.line((8,5,55,5),fill='#a9aa9e',width=2)
        row_tiles(inset,row,ids)

    # Replace the entire arch in world space. It is built from 60 cells
    # in the recording, most of which are shared with unrelated platforms.
    geometry=json.loads((root/'data/stone-arch.json').read_text())
    width,height=len(geometry[0]),len(geometry)
    portal=arch.resize((width*32,height*32),SMOOTH).convert('RGBA')
    y,x=np.indices((portal.height,portal.width),dtype=float)
    u=(x+.5)/portal.width;v=(y+.5)/portal.height
    dist=np.sqrt(((u-.50)/.50)**2+(np.minimum(v-.62,0)/.62)**2)
    mask=np.clip((1.015-dist)*48,0,1)
    portal.putalpha(Image.fromarray((mask*255).astype('uint8')))
    unique=[(x,y,t) for y,row in enumerate(geometry) for x,t in enumerate(row) if 0x921<=t<=0x938]
    gray_num=int.from_bytes(GRAY,'big')
    # Assign the unique corner cells directly. Shared cells get alternatives
    # on both sides where possible so a partially visible arch still matches.
    arch_rules=[]
    for y,row in enumerate(geometry):
        for x,t in enumerate(row):
            add=section(portal,x,y)
            if not add.getchannel('A').getbbox():continue
            base=materials.get((t,GRAY))
            if base is None:base=materials.get((0x961 if y%2==0 else 0x971,GRAY)) if t!=0x901 else Image.new('RGBA',(32,32),'#191b22')
            tile=base.copy();tile.alpha_composite(add)
            if 0x921<=t<=0x938:
                materials[t,GRAY]=tile
                continue
            anchors=sorted(unique,key=lambda q:abs(q[0]-x)+abs(q[1]-y))
            choices=[anchors[0]]
            for half in [[a for a in anchors if a[0]<=x],[a for a in anchors if a[0]>=x]]:
                if half and half[0] not in choices:choices.append(half[0])
            for ax,ay,at in choices:
                arch_rules.append((t,gray_num,tile,(ax-x)*8,(ay-y)*8,at,gray_num))
    nearby[:0]=arch_rules

    boot,bomb1,bomb2,flash,explosion,smoke=sheet('boot-bomb',2,3)
    for base,art in [(0x982,boot),(0x984,bomb1)]:
        panel=Image.new('RGBA',(64,64),'#1f1a21');d=ImageDraw.Draw(panel)
        d.rounded_rectangle((1,1,62,62),radius=5,outline='#efbe72',width=3)
        d.rounded_rectangle((5,5,58,58),radius=3,outline='#624732',width=2)
        fit_center(panel,art,(7,6,57,57))
        for y in (0,1):
            for x in (0,1):materials[base+16*y+x,SAND]=section(panel,x,y)
    # The first two frames use a narrow pair of sprite tiles. Preserve the
    # bomb's aspect ratio so its iron body stays round even in that layout.
    layouts=json.loads((root/'data/effects.json').read_text())['burst']
    bomb_fx={}
    for i,(layout,art) in enumerate(zip(layouts,[bomb1,bomb2,explosion,smoke])):
        ink=drawpose(layout);w,h=ink.size
        stage=Image.new('RGBA',(w*4,h*4))
        box=tuple(4*v for v in ink.getbbox())
        fit_center(stage,art,box)
        if i==2:
            bx,by,rx,ry=box;cx=(bx+rx)//2;cy=(by+ry)//2
            fit_center(stage,flash,(cx-9,cy-9,cx+9,cy+9))
        for x,y,t,_,_ in layout:bomb_fx[t]=stage.crop((x*4,y*4,x*4+32,y*4+32))
    for t,hx in keys:
        p=bytes.fromhex(hx)
        if t in bomb_fx and p[0]==255:
            im=bomb_fx[t]
            if p[1:]==bytes([15]*3):
                silhouette=Image.new('RGBA',im.size);silhouette.putalpha(im.getchannel('A'));im=silhouette
            materials[t,p]=im
        elif p in [bytes.fromhex('0F021707'),bytes.fromhex('0F0F070F')] and (t,SAND) in materials:
            materials[t,p]=ImageEnhance.Brightness(materials[t,SAND]).enhance(.54 if p[1]==2 else .23)
    previous.update(materials)
