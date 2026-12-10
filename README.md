# nux-mg400-gen1-to-gen2

Converts NUX MG-400 presets made on the old firmware (V2.x, "Gen1") so they work properly on the new one (V3.0.x, "Gen2").

**Just want it to work? Use the [converter in your browser](https://vanyanad.github.io/nux-mg400-gen1-to-gen2/).** Drop your `.mg400patch` files in, download the converted ones, import them in QuickTone. Nothing to install, and your files never leave your computer.

<a href="https://buymeacoffee.com/vanyand"><img src="https://img.shields.io/badge/Buy%20me%20a%20coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy me a coffee"></a>

---

I updated my MG-400 to V3.0.3 and most of my presets broke in one way or another. Some went silent after switching until I power-cycled the unit. Scenes switched but didn't change anything. The volume pedal did nothing. Everything was way too loud, and in headphones there was a crackle and a harsh, glassy top end even with the master turned down. If that sounds familiar, this might help.

## Already updated?

That's the usual case, and it's fine. You need your old presets as `.mg400patch` files:

- presets you bought (TWS and other packs are made for the old firmware), or ones you downloaded;
- a backup you exported from the old QuickTone (2.5.x) before updating, either single presets or the "all presets" file.

If you have none of those, there's nothing to convert: whatever QuickTone imported for you is already broken, and the only way back to the original data is the original file.

## What's going on

There are two separate problems.

QuickTone 2.6 imports old presets almost as-is, but the Gen2 preset format is different. Gen2 stores three scene blocks with their own settings (Gen1 had one block plus on/off masks), the volume pedal block has to be switched on, the level field is laid out differently and so is the chain order. Gen2 reads the old data wrong, and sometimes the DSP just hangs.

The second one is the cab IRs. A lot of third-party IRs (including ones in paid preset packs) boost the signal by 9-12 dB. Gen1 didn't care. Gen2 clips internally, which is where the crackle and the glassy sound come from.

## What the converter does

It rebuilds each preset in the Gen2 layout. I worked out the rules by diffing NUX's own factory presets between V2.1.1 and V3.0.3: they ship the same 56 presets on both, so you can see exactly how they converted them. Knob values, amp/effect models and the embedded IR are left alone.

Then, in every scene, it turns the cab level down so the IR peaks around +1 dB. The preset level stays where the original had it. So converted presets come out quieter, just turn up the master volume on the pedal.

I first had the converter raise the preset level to make up for the IR cut. Bad idea: that boost sits at the very end of the chain and clipped the output, and that was most of the crackle left on my presets. Putting the original level back fixed it.

I tested it on my own unit (V2.1.1 → V3.0.3) with 15 presets. All of them had some of the problems above, and all of them work now. Gen2 amp models don't sound exactly like Gen1 though, so use your ears and tweak if needed.

## Importing

In **QuickTone 2.6** (the Gen2 version), with the MG-400 connected:

1. Click the import icon (the tray with a down arrow).
2. Pick one converted file.
3. Choose the slot, click Import.

One file at a time. QuickTone 2.6 silently ignores old "all presets" files, so don't bother with those. Then play through each preset: sound after switching away and back, scenes actually change something, the pedal works, the heaviest scene is clean.

## Still crackles?

Two of my 15 presets still crackled a little after conversion, mostly on palm mutes. In both, the compressor sat **after the cab** in the chain, so it was adding gain to an already hot signal. The converter flags these presets ("compressor after the cab").

What fixed it, in QuickTone:

1. Drag the compressor to the start of the chain, right after the noise gate.
2. If it's still there, turn the amp's LEVEL down a bit (it's the third knob on most amps; NUX lowered it on its own presets when moving them to Gen2, none of theirs go above 93).
3. If it's still there, pull back any big low-end boost in the EQ.

First check the preset level in the PL block, though: if it's way above the original, bring it back down. Get the volume back with the master knob, not the preset level. Remember Gen2 keeps settings **per scene**, so change all three scenes.

## Command line

Same converter as a Python script, if you'd rather not use the browser or want to batch things. Needs Python 3, no extra packages.

- macOS: Python is already there, use `python3`.
- Windows: install Python from [python.org](https://www.python.org/downloads/) and use `py` instead of `python3` below.

```bash
# see what's in a file: slots, names, how hot each IR is
python3 mg400_gen2.py --info MG400AllPatch.mg400patch

# convert slots 1A-4D into a folder
python3 mg400_gen2.py gen2_out MG400AllPatch.mg400patch --slots 1A-4D

# single preset files work too
python3 mg400_gen2.py gen2_out "My Preset.mg400patch"
```

Options:

- `--slots 1A,1B,2A-3D` only convert these slots
- `--no-headroom` only fix the layout, don't touch IR/preset levels
- `--target-db` IR peak target, default 1.0
- `--max-level-db N` raise the preset level to make up for the IR cut, up to N dB (off by default, not recommended)

## If you're still on the old firmware

Do this before updating and you'll have an easy way back:

1. Export all presets from QuickTone 2.5 and copy its IR folder (`~/Library/Application Support/NUX/MG400` on a Mac, `%APPDATA%\NUX\MG400` on Windows if it's there). Keep the old firmware installer too.
2. Update. Firmware and QuickTone are at https://nux.cherubtechnology.com. Hold ▼ + CTRL1 while powering on to get into update mode. Afterwards do FACTORY RESET and then EXP CALIBRATION.
3. Convert your backup and import it as above.

To go back: flash the old firmware, open the old QuickTone, import your backup.

## Something didn't convert well?

[Open an issue](https://github.com/VanyaNad/nux-mg400-gen1-to-gen2/issues/new/choose) with your firmware version, where the preset came from and what's wrong. It has only been tested on one unit so far, so reports help a lot. Please don't attach paid presets.

Notes on the file format are in [FORMAT.md](FORMAT.md), in case you want to dig in.

## Saved your presets?

If this helped, you can [buy me a coffee](https://buymeacoffee.com/vanyand). Totally optional, the converter stays free.

## Disclaimer

Not affiliated with NUX / Cherub Technology. Back up your presets first. No warranty.

## License

MIT
