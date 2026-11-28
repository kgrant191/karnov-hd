"""Verify the installed pack can paint solid Level 4 terrain with no camera latch."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

SOURCE = Path(__file__).resolve().parent
VISIBLE_PALETTES = {0x0F312111, 0x0F312919, 0x0F180609}


def verify(rom, pack):
    data = rom.read_bytes()
    start = 16 + data[4] * 16384 + (512 if data[6] & 4 else 0)
    bits = np.unpackbits(np.frombuffer(data[start:], dtype='u1')).reshape(-1, 16, 8)
    chr_pixels = bits[:, :8] + 2 * bits[:, 8:]
    atlas = []
    rules = {}
    for line in (pack / 'hires.txt').read_text().splitlines():
        if line.startswith('<img>'):
            with Image.open(pack / line[5:]) as image:
                atlas.append(image.convert('RGBA').getchannel('A'))
        if line.startswith('<tile>'):
            image, tile, palette, x, y, *_ = line[6:].split(',')
            rules.setdefault((int(tile, 16), int(palette, 16)), (int(image), int(x), int(y)))
    observed = json.loads((SOURCE / 'stage4-observed.json').read_text())['background']
    ground_tiles = {tile for tile, _ in observed if 0xB00 <= tile <= 0xB77}
    checked = 0
    for tile, palette in ((tile,pal) for tile in ground_tiles for pal in VISIBLE_PALETTES):
        page, x, y = rules[(tile, palette)]
        alpha = np.asarray(atlas[page].crop((x, y, x + 32, y + 32)))
        if tile == 0xB00:
            assert not alpha.any(), 'Open sky must remain transparent'
        else:
            solid = np.repeat(np.repeat(chr_pixels[tile] != 1, 4, axis=0), 4, axis=1)
            assert np.all(alpha[solid] == 255), f'Missing terrain at {tile:04X} / {palette:08X}'
        checked += 1
    assert checked > 0
    print(f'{checked} Level 4 tile and palette combinations passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', type=Path)
    parser.add_argument('pack', type=Path)
    args = parser.parse_args()
    verify(args.rom, args.pack)
