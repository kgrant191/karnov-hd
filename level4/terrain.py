"""Paint Level 4's PPU tiles. Terrain placement comes entirely from the NES."""
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix, diags
from scipy.sparse.csgraph import connected_components, laplacian
from scipy.sparse.linalg import spsolve

from survey import tiles
from world import layout


def texture(sheet, box, period=128):
    # Mirror both axes so adjacent texture repeats meet without a seam.
    side = period // 2
    # Keep foreground ice facets at full painting scale. Cropping the material
    # here preserves their size even when the same small NES tile repeats.
    x0,y0,x1,y1=box
    cx=(x0+x1)//2
    cy=(y0+y1)//2
    radius=48
    crop=sheet.crop((cx-radius,cy-radius,cx+radius,cy+radius)).resize((side,side),Image.Resampling.LANCZOS)
    a = np.asarray(crop).astype('f4')
    row = np.concatenate((a, a[:, ::-1]), axis=1)
    return np.concatenate((row, row[::-1]), axis=0)


def slate_patches():
    # Most rock metatiles repeat every 16 NES pixels. Overlap unreflected
    # samples so a vein keeps its direction when it crosses that boundary.
    with Image.open('work/slate.png') as source:
        stone = np.asarray(source.convert('RGB').resize((448, 448), Image.Resampling.LANCZOS), dtype='f4')
    period, overlap = 64, 12
    y, x = np.mgrid[:period, :period]
    t = np.clip(np.arange(period) / (overlap - 1), 0, 1)
    t = t * t * (3 - 2 * t)

    def patch(top, left):
        a = stone[top:top + period + overlap, left:left + period + overlap].copy()
        a[:, :overlap] = a[:, period:] * (1 - t[:overlap, None]) + a[:, :overlap] * t[:overlap, None]
        a[:overlap] = a[period:] * (1 - t[:overlap, None, None]) + a[:overlap] * t[:overlap, None, None]
        return a[:period, :period]

    shared = patch(148, 220)
    edge = np.minimum.reduce((x, y, period - 1 - x, period - 1 - y))
    interior = np.clip(edge / 9, 0, 1)[..., None]
    return [shared * (1 - interior) + patch(top, left) * interior
            for top, left in [(22, 44), (94, 225), (186, 32), (304, 280)]]


def slope_light(grid, solid, rock):
    # Fit a lighting mesh to the original ridge. Two tiles sharing an edge
    # anywhere on the map must also share the lighting along that whole edge.
    # This keeps the shadow continuous as the NES reuses tiles farther uphill.
    ids = np.unique(grid[rock])
    size = 9
    vertex = np.arange(len(ids) * size * size).reshape(len(ids), size, size)
    index = {tile: i for i, tile in enumerate(ids)}
    joins = []
    for horizontal in (True, False):
        terrain = grid if horizontal else grid.T
        mask = rock if horizontal else rock.T
        shared = mask[:, :-1] & mask[:, 1:]
        pairs = np.stack((terrain[:, :-1][shared], terrain[:, 1:][shared]), axis=1)
        for a, b in np.unique(pairs, axis=0):
            left, right = vertex[index[a]], vertex[index[b]]
            joins.extend(zip(left[:, -1], right[:, 0]) if horizontal else zip(left[-1], right[0]))
    n = vertex.size
    start, end = np.asarray(joins).T
    adjacency = coo_matrix((np.ones(len(start)), (start, end)), shape=(n, n))
    count, shared_index = connected_components(adjacency, directed=False)
    mesh = shared_index[vertex]

    sunlight = np.exp(-ndi.distance_transform_edt(solid) / 14)
    sunlight = np.pad(sunlight, ((0, 1), (0, 1)), mode='edge')
    windows = np.lib.stride_tricks.sliding_window_view(sunlight, (size, size))[::8, ::8]
    targets = np.stack([windows[grid == tile].mean(axis=0) for tile in ids])
    rhs = np.bincount(mesh.ravel(), weights=targets.ravel(), minlength=count)
    weights = np.bincount(mesh.ravel(), minlength=count)
    a = np.r_[mesh[:, :, :-1].ravel(), mesh[:, :-1, :].ravel()]
    b = np.r_[mesh[:, :, 1:].ravel(), mesh[:, 1:, :].ravel()]
    edges = coo_matrix((np.ones(len(a)), (a, b)), shape=(count, count)).tocsr()
    field = spsolve(diags(weights, dtype=float) + 9 * laplacian(edges + edges.T), rhs)
    uv = (np.indices((32, 32), dtype=float) + .5) / 4
    return {tile: ndi.map_coordinates(field[nodes], uv, order=1) for tile, nodes in zip(ids, mesh)}


def floor_tiles():
    _, grid = layout()
    height, width = grid.shape
    bits = tiles[0xb00 + grid.astype(int)].transpose(0,2,1,3).reshape(height*8, width*8)
    cave = np.isin(grid, np.r_[0x48:0x52, 0x6b:0x6f]).repeat(8,0).repeat(8,1)
    ladders = np.isin(grid, [0x6f,0x70]).repeat(8,0).repeat(8,1)
    green = np.isin(grid, np.r_[0x18:0x1c, 0x53:0x6b, 0x77]).repeat(8,0).repeat(8,1)
    sky_color = (bits == 1) & ~cave & ~ladders
    blank = (grid == 0).repeat(8,0).repeat(8,1)
    labels, _ = ndi.label(sky_color)
    air = np.isin(labels, np.unique(labels[blank & sky_color]))
    solid = ~air
    # Snow and distant sky share an NES color. An exposed platform's first
    # inked contour in each column marks its cap. Keep the snow below it solid.
    rims = (1, 2, 0x2c, 0x2d, 0x32, 0x3c, 0x3d)
    for y,x in np.argwhere(np.isin(grid, rims)):
        patch = bits[y*8:y*8+8, x*8:x*8+8]
        solid[y*8:y*8+8, x*8:x*8+8] |= np.maximum.accumulate(patch != 1, axis=0)
    solid[blank] = False
    solid[cave | ladders] = True
    # At a cliff top the ridge is measured vertically, including the ice
    # shelves above the tunnels. The collision contour stays in native pixels.
    above = ~solid | cave
    from_top = np.full(bits.shape, 12, dtype='f4')
    for d in range(9,0,-1):
        exposed = np.zeros_like(above)
        exposed[d:] = above[:-d]
        from_top[exposed & solid & ~cave & ~green & ~ladders] = d-1
    signed = ndi.distance_transform_edt(solid) - ndi.distance_transform_edt(~solid)
    relief = ndi.gaussian_filter(np.choose(bits,[-.45,.23,.12,-.16]).astype('f4'),.66)
    sheet = Image.open('work/stone.png').convert('RGB')
    w,h=sheet.size
    ice=texture(sheet,(25,25,w//2-26,h//2-26))
    snow=texture(sheet,(w//2+24,18,w-32,h//2-24))
    slate = slate_patches()
    daylight = slope_light(grid, solid, (green | cave | ladders)[::8, ::8])
    ypix,xpix=np.mgrid[0:32,0:32]
    depth_pad=np.pad(from_top,8,mode='edge')
    shade_pad=np.pad(relief,8,mode='edge')
    dist_pad=np.pad(signed,8,mode='edge')
    result={}
    for tile in np.unique(grid):
        tile=int(tile)
        if tile==0:
            result[tile]=Image.new('RGBA',(32,32))
            continue
        ys,xs=np.where(grid==tile)
        # Use the most common arrangement of neighboring cells, then assign
        # a repeating texture phase that also works at camera and screen edges.
        examples=[]
        for y,x in zip(ys,xs):
            if not (0<y<height-1 and 0<x<width-1):continue
            a=solid[y*8:y*8+8,x*8:x*8+8]
            cap=from_top[y*8:y*8+8,x*8:x*8+8]<6
            examples.append((int(y),int(x),(a.tobytes(),cap.tobytes(),int(y%4),int(x%4))))
        if not examples:
            y,x=int(ys[0]),int(xs[0])
        else:
            common=Counter(k for y,x,k in examples).most_common(1)[0][0]
            y,x=next((y,x) for y,x,k in examples if k==common)
        def cell(field):
            # Interpolate through the cell boundary, then crop the center.
            a=field[y*8:y*8+24,x*8:x*8+24].astype('f4')
            return np.asarray(Image.fromarray(a).resize((96,96),Image.Resampling.BILINEAR))[32:64,32:64]
        phase_y=(ypix+32*(y%4))%128
        phase_x=(xpix+32*(x%4))%128
        def sample(material):
            # The 64px component has the same phase in all repetitions of a
            # metatile. A lower-contrast 128px field breaks up its interior.
            edge=np.minimum.reduce((xpix,ypix,31-xpix,31-ypix))
            blend=(.28+.53*np.clip(edge/5,0,1))[...,None]
            fine=material[(2*phase_y)%128,(2*phase_x)%128]
            return (1-blend)*fine+blend*material[phase_y,phase_x]
        depth=cell(depth_pad)
        shade=cell(shade_pad)
        rgb=sample(ice)*[.79,.88,1.0]*(1+shade[...,None]*.65)
        frost=np.clip((5.8-depth)/4.8,0,1)
        cap=np.clip(sample(snow)*.76+[54,63,65],0,255)
        rgb=rgb*(1-frost[...,None])+cap*frost[...,None]
        underside=np.exp(-((depth-4.9)/.85)**2)
        rgb*=1-.23*underside[...,None]
        if green[y*8+4,x*8+4] or cave[y*8+4,x*8+4] or ladders[y*8+4,x*8+4]:
            # The slope is one rock face. Only exposed edges catch daylight.
            # Colouring whole cells by map class creates a staircase at the
            # boundary between the slope and the tunnel.
            variant = 1 if tile < 0x48 else int(np.searchsorted([0x50, 0x5b, 0x6b], tile, side='right'))
            rock = slate[variant][phase_y % 64, phase_x % 64]
            light = daylight[tile]
            rgb = rock * [.64, .69, .75] + [4, 6, 8] + light[...,None] * [62, 64, 60]
            if green[y*8+4,x*8+4]:
                distance = cell(dist_pad)
                rim = np.clip(1 - np.maximum(0, distance - .5) / 3, 0, 1)
                rgb += rim[...,None] * [27, 28, 26]
        alpha=np.clip(cell(dist_pad)*1.3+.5,0,1)
        # Stored at native 4× resolution. Never cut a hole in an inked
        # hardware pixel just because a neighboring white highlight is sky.
        hard=(bits[y*8:y*8+8,x*8:x*8+8]!=1).repeat(4,0).repeat(4,1)
        alpha=np.maximum(alpha,hard)
        img=np.dstack((np.clip(rgb,0,255).astype('u1'),(alpha*255).astype('u1')))
        result[tile]=Image.fromarray(img)
    return result


def paint_volcanoes(terrain, artwork):
    """Place the resting cone in the map and return its NES warning sprites."""
    artwork = artwork.convert('RGBA')
    bounds = artwork.getchannel('A').point(lambda a: 255 if a >= 32 else 0).getbbox()
    cone = Image.new('RGBA', (128, 64))
    cone.paste(artwork.crop(bounds).resize((126, 60), Image.Resampling.LANCZOS), (1, 4))

    # Heat the existing fissures and crater rim without moving the rock face.
    rgba = np.asarray(cone)
    rgb = rgba[:, :, :3].astype('f4')
    red, green, blue = rgb.transpose(2, 0, 1)
    cracks = np.clip((red - np.maximum(green, blue) - 2) / 32, 0, 1)
    glow = np.clip(.19 + .9 * ndi.gaussian_filter(cracks, 2.4), 0, .9)
    lit = rgb * (1 - .22 * glow[..., None]) + glow[..., None] * [200, 56, 6]
    lit += cracks[..., None] * [130, 100, 23]
    hot = Image.fromarray(np.dstack((np.uint8(np.clip(lit, 0, 255)), rgba[:, :, 3])))

    warnings = {}
    for ceiling, bg_start, sprite_start in [(False, 0x5b, 0x5de), (True, 0x63, 0x5e6)]:
        resting = cone.transpose(Image.Transpose.FLIP_TOP_BOTTOM) if ceiling else cone
        heated = hot.transpose(Image.Transpose.FLIP_TOP_BOTTOM) if ceiling else hot
        # The NES OAM Y coordinate starts one scanline below the map cell.
        warning = heated.crop((0, 4, 128, 68))
        for row in range(2):
            for col in range(4):
                box = (col * 32, row * 32, (col + 1) * 32, (row + 1) * 32)
                bg_id = bg_start + (col // 2) * 4 + row * 2 + col % 2
                terrain[bg_id].alpha_composite(resting.crop(box))
                warnings[sprite_start + col * 2 + row] = warning.crop(box)
    return warnings
