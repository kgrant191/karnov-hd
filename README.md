# Karnov HD v0.4.1

This review build covers the opening and Levels 1–4. The installable HD pack is in `pack/`. Level 4 artwork and captured layouts are in `level4/`. The reference movies are in `replays/`.

To rebuild the current pack, install the Python dependencies and run the following from the repository root.

```sh
python3 -m pip install -r requirements.txt
python3 level4/rebuild.py "/path/to/Karnov (USA).nes"
```

A shallow checkout can use `--base-zip /path/to/Karnov_HD_v0.3.2.zip`. To install, zip the contents of `pack/` at the archive root or use the supplied review ZIP.

## Level 1 authoring history

The opening and Level 1 of Karnov (USA) are complete. This branch includes the editable artwork, the installable pack in `pack/`, and the reference recording in `replays/level-1.mmo`.

### Rebuild the original Level 1 pack

Use Python 3 with the packages listed in requirements.txt. Supply the same USA ROM used for the opening and Stage 1 movie.

```sh
python3 -m pip install -r requirements.txt
python3 build.py "/path/to/Karnov (USA).nes"
```

The build writes `hires.txt` and the PNGs into `pack/`. Zip the contents of that directory at the archive root for installation. The ROM SHA-1 is CE5DA31FF7E5783D4E64B8CA015602778C22C49B.

## Editing

The `art/` folder holds the painted artwork before resizing and tile slicing. Color-keyed sheets use magenta around every sprite. Preserve the order of the cells when editing animation. The game controls their position, direction, and timing.

`data/capture.json` contains the observed tile and palette combinations, sprite placements, and the opening statue's tile layout. `base_art/` holds edge-scaled fallback tiles used by this build. `build.py` composes the final atlas pages, palette variations, and neighbor rules for repeated scenery. The sky and title crest are separate screen-conditioned images.

## Replay checkpoints

Open the matching ROM in MesenCE 2.2.1 and play `replays/level-1.mmo` from the Movies menu. It contains 10,127 input rows and a console power cycle on row 1,064. Replay from the supplied starting state. The route covers the title, Stage 1 intro, desert, death and restart, ladder, town facades, flying enemies, a vertical split between the playfield and HUD, the green boss, and the Stage 2 opening. Stage 2 gameplay awaits its own art pass.

## Stage 1 replay revisions in v0.1.1

The rotating boulder, returning lightning and materialization outline, projectile and hit animations, boss casting pose, score numerals, READY and PAUSE lettering, and empty inventory slots have dedicated artwork. The desert trunks, town shutters, damaged plaster, and stonework use the new ruins material sheet.

`stage_one.py` builds these replacements. The two-by-four sheet `art/impact-master.png` stores four fire effects across the top and four blue effects across the bottom. `data/effects.json` stores the sprite layouts from the movie, including the tiles the boss swaps for three flash frames during its attack.

## Stage 1 scrolling and item revisions in v0.1.2

`town_revision.py` builds the painted masonry arch, stone piers, window sections, leather boot, and bomb sprites. The arch layout is in `data/stone-arch.json`. The tile IDs common to other walls use nearby arch stones to identify the correct artwork. The windows use fixed middle sections that can repeat as the original nametable scrolls.

`art/town-stone-master.png` contains the plaster, shutters, ashlar, and arch. `art/boot-bomb-master.png` contains the boot, bomb, fuse and detonation frames. `build.py` also corrects stale palette combinations in the outer columns. The pack's overscan is 8 pixels at the top, right and bottom, and 16 at the left. The full Stage 1 timer and inventory fit inside the resulting 232 × 224 NES viewport.

## Level 1 completion in v0.1.3

The gray supports beneath the fortress walkway now have a single face. Their outer bevels run from cap to foot. Each half uses the cap directly above it to select the correct stone as it scrolls into view.
