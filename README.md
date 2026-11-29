# Karnov HD

A 4× graphics pack for the USA NES release of Karnov. Version 1.0.0 covers the title screen, all nine levels and the ending.

## Install

1. Download **Karnov_HD_v1.0.0.zip** from the GitHub release.
2. Open your USA copy of Karnov in MesenCE 2.2.1 and enable NES HD packs.
3. Choose **Tools → HD Packs (NES) → Install HD Pack** and select the downloaded ZIP.
4. Reopen the ROM.

The supported whole-file ROM SHA-1 is `CE5DA31FF7E5783D4E64B8CA015602778C22C49B`.

## Pack and replays

The complete installable pack lives in `pack/`. It includes the tile rules, sprite atlases, scrolling scenery and display patch. To recreate the release ZIP from the tagged source, run this command at the repository root.

```sh
git archive --format=zip --output=Karnov_HD_v1.0.0.zip v1.0.0:pack
```

The `replays/` directory contains 18 Mesen recordings used for release regression. The opening and Level 1 movies are at its root. Levels 2–9 have their own directories, including both Level 3 and Level 9 routes and the focused clips for the strongman jump, shield cave and bomb walls.

The original authoring files are in `art/`, `base_art/`, `data/` and `level4/`. The Level 1 and Level 4 Python scripts reproduce those historical milestones. Use the tagged `pack/` tree to package the complete release.
