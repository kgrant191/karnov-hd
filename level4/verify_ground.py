"""Verify the installed pack can paint solid Level 4 terrain with no camera latch."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

SOURCE = Path(__file__).resolve().parent
VISIBLE_PALETTES = {0x0F312111, 0x0F312919, 0x0F180609}


def verify_slope(atlas, rules):
    # These are the five light-to-shadow joins on the hill above the vents.
    # Fine grain can cross a boundary, but the whole edge cannot change colour.
    joins = [(0xb53, 0xb6d, True), (0xb54, 0xb6b, True), (0xb58, 0xb6b, True),
             (0xb18, 0xb6b, False), (0xb53, 0xb6c, False)]
    for palette in VISIBLE_PALETTES:
        for first, second, horizontal in joins:
            edges = []
            for tile, side in [(first, -1), (second, 0)]:
                page, x, y = rules[tile, palette]
                pixels = np.asarray(atlas[page].crop((x, y, x + 32, y + 32)))
                edge = pixels[:, side, :3] if horizontal else pixels[side, :, :3]
                edges.append(edge.mean(axis=0))
            assert np.abs(edges[0] - edges[1]).max() < 14, f'Slope seam at {first:04X}/{second:04X}'
    print('Hillside joins passed in all three gameplay palettes.')


def verify_volcanoes(atlas, rules, warning_rules):
    with Image.open(SOURCE / 'art' / 'volcano.png') as source:
        art = source.convert('RGBA')
    bounds = art.getchannel('A').point(lambda a: 255 if a >= 32 else 0).getbbox()
    cone = Image.new('RGBA', (128, 64))
    cone.paste(art.crop(bounds).resize((126, 60), Image.Resampling.LANCZOS), (1, 4))

    def assemble(tile_ids, palette, table):
        result = Image.new('RGBA', (128, 64))
        for i, tile in enumerate(tile_ids):
            page, x, y = table[tile, palette]
            result.paste(atlas[page].crop((x, y, x + 32, y + 32)), (i % 4 * 32, i // 4 * 32))
        return np.asarray(result)

    vents = [(0xb5b, 0x5de, cone), (0xb63, 0x5e6, cone.transpose(Image.Transpose.FLIP_TOP_BOTTOM))]
    for bg, sprite, facing in vents:
        reference = np.asarray(facing)
        inside = reference[:, :, 3] == 255
        for palette in VISIBLE_PALETTES:
            ground = assemble([bg + i for i in (0, 1, 4, 5, 2, 3, 6, 7)], palette, rules)
            assert np.array_equal(ground[inside], reference[inside]), f'Lost volcano at {bg:04X}'
        flash = assemble([sprite + i for i in (0, 2, 4, 6, 1, 3, 5, 7)], 0xff0f2616, warning_rules)
        # OAM starts one NES scanline below the background. The warning must
        # light the same rock face and leave the surrounding terrain visible.
        assert np.array_equal(flash[:-4, :, 3], reference[4:, :, 3]), 'Volcano warning shifted'
        mask = inside[4:]
        rise = flash[:-4, :, 0].astype(int) - reference[4:, :, 0].astype(int)
        assert np.median(rise[mask]) > 20, 'Missing pre-eruption glow'
    print('Floor and ceiling volcanoes and their warning sprites passed.')


def verify(rom, pack):
    data = rom.read_bytes()
    start = 16 + data[4] * 16384 + (512 if data[6] & 4 else 0)
    bits = np.unpackbits(np.frombuffer(data[start:], dtype='u1')).reshape(-1, 16, 8)
    chr_pixels = bits[:, :8] + 2 * bits[:, 8:]
    atlas = []
    rules = {}
    warning_rules = {}
    for line in (pack / 'hires.txt').read_text().splitlines():
        if line.startswith('<img>'):
            with Image.open(pack / line[5:]) as image:
                atlas.append(image.convert('RGBA'))
        if line.startswith(('<tile>', '[alpine]<tile>')):
            table = rules if line.startswith('<tile>') else warning_rules
            image, tile, palette, x, y, *_ = line.split('<tile>')[1].split(',')
            table.setdefault((int(tile, 16), int(palette, 16)), (int(image), int(x), int(y)))
    observed = json.loads((SOURCE / 'stage4-observed.json').read_text())['background']
    ground_tiles = {tile for tile, _ in observed if 0xB00 <= tile <= 0xB77}
    checked = 0
    for tile, palette in ((tile,pal) for tile in ground_tiles for pal in VISIBLE_PALETTES):
        page, x, y = rules[(tile, palette)]
        alpha = np.asarray(atlas[page].crop((x, y, x + 32, y + 32)))[:, :, 3]
        if tile == 0xB00:
            assert not alpha.any(), 'Open sky must remain transparent'
        else:
            solid = np.repeat(np.repeat(chr_pixels[tile] != 1, 4, axis=0), 4, axis=1)
            assert np.all(alpha[solid] == 255), f'Missing terrain at {tile:04X} / {palette:08X}'
        checked += 1
    assert checked > 0
    print(f'{checked} Level 4 tile and palette combinations passed.')
    verify_slope(atlas, rules)
    verify_volcanoes(atlas, rules, warning_rules)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', type=Path)
    parser.add_argument('pack', type=Path)
    args = parser.parse_args()
    verify(args.rom, args.pack)
