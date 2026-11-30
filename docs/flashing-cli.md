# Flashing your own build (terminal and local web flasher)

Two ways to put a build from `tools/build_current.py` (`build/current/build/dm32*/rfoundry_dm32.bin`, without the
codec) on a DM-32UV: `tools/flash_dm32.py` from the terminal, or the web flasher served from your own machine by
`tools/serve_flasher.py`. Both take the AMBE codec from Baofeng's stock firmware file and merge it in. The codec is
never stored in this repository, and the merged images stay under `build/`, which git ignores.

## Terminal: `tools/flash_dm32.py`

The tool wraps RadioFoundry's own flashing code: rfoundry's `serialflash.py`, `tools/hrc7000_codec.py`,
`tools/serial_loader.py` and `stub/stubtool.py`. It uses the copies from the commit that `tools/build_current.py`
builds on, either `build/current` or, the first time without a build tree, a clone in `build/radiofoundry-tools`.
It doesn't use a protocol of its own. You need Python 3 and pyserial (`pip install pyserial`, or the distribution
package). Your user must be in the group that owns the port (`uucp` on Arch, `dialout` on Debian/Ubuntu).

```sh
# 1. Check everything and write the merged image without touching the radio. The stock file is kept in
#    ~/.cache/dm32-nxdn-p25/stock/, so later runs don't need --stock. The ZIP from Baofeng works too.
python3 tools/flash_dm32.py --dry-run --stock ~/Documents/DM32UV/stock-firmware/Baofeng_DM-32UV_Firmware_v1.01.048/DM32_L01_048_20250821.bin

# 2. Flash (default image: build/current/build/dm32/rfoundry_dm32.bin)
python3 tools/flash_dm32.py
python3 tools/flash_dm32.py --variant multimode           # build/current/build/dm32-multimode/rfoundry_dm32.bin
python3 tools/flash_dm32.py path/to/rfoundry-dm32-X.bin   # a release image; its .json next to it is checked
make flash FLASH_ARGS="--variant dmr-fm"                  # the same through make (also: make flash-dry-run)
```

Before anything is written, the tool:

- checks the image: its SHA-256 against its manifest (for a release), the board, that it fits 0x0300C000..0x030E7FFF
  outside the bootloader and the codec slot, and that it is a RadioFoundry build;
- checks the stock file by SHA-256 against the supported Baofeng builds. DM32.01.L01.048, the file Baofeng
  publishes, is one of them;
- builds the codec slot (header, the stock codec code and tables, relocation list) and parses it back;
- writes `build/flash/<image>_codec.bin` (the bytes sent), `<image>_codec_BFUV32.bin` (the same image as a Baofeng
  firmware file) and `<image>_codec.plan.json`;
- prints the plan with every hash and address range and asks `Flash this ...? [y/N]`.

Then it tells you to enter update mode:

1. Switch the radio off and leave the programming cable plugged in.
2. Hold PTT and SK1 (the side key just below PTT) and switch the radio on.
3. The green LED comes on and the screen stays dark. Release the keys and press Enter.

The loader erases 0x0300C000..0x030FFFFF, including the codec slot, then takes 974 blocks of 1 KB. That takes about
1.5 minutes at 115200 baud. The radio then restarts, and the tool asks RadioFoundry over the cable which git version
and codec it reports. `--no-verify` skips that check. The Baofeng bootloader below 0x0300C000 is never written, so
update mode always stays available. If a flash stops partway, enter update mode again and run the same command.

Other commands:

| Command | What it does |
|---|---|
| `--probe` | Identifies the update mode loader (steps 1-3 only, expects `BFUV32-V2`) and writes nothing. The loader answers once per power-on, so switch the radio off and on again in update mode before you flash. |
| `--status` | Asks a radio running RadioFoundry for VERSION and stub entry (read only). |
| `--rfoundry-enter` | Flashes over a running RadioFoundry without update mode (see below). |
| `--list-ports` | Lists USB-serial cables (nothing is opened). |
| `--port /dev/ttyUSB0` | Names the cable when it isn't the only one. |
| `--no-cache` | Doesn't read or remember the stock file in the cache. |

### Fast path: `--rfoundry-enter`

When the radio already runs a RadioFoundry build with `CONFIG_STUB_ENTRY=y` (the releases and the default build
have it), RadioFoundry can load the RAM stub over its debug link. The stub compares the image with the flash by CRC,
rewrites only the 4 KB sectors that differ, checks each one and restarts the radio. You don't hold any keys and the
boot ROM isn't involved. If you give no stock file, the codec slot is left as it is. That is allowed only when the
radio reports a working codec. If you do give one, or it is cached, the slot is written too, and an unchanged slot
costs only the CRC comparison.

```sh
python3 tools/flash_dm32.py --status           # radio switched on normally: is stub entry offered?
python3 tools/flash_dm32.py --rfoundry-enter
```

This route runs at 115200 baud on the same cable as normal-mode serial (the stub keeps that rate, and serialflash
never raises it). It has not been tried on this radio with a CH340 cable yet. Run `--status` first. If it fails, use
update mode, which always works.

## Local web flasher: `tools/serve_flasher.py`

```sh
python3 tools/serve_flasher.py        # then open http://localhost:8032/en/flash/ (or /flash/ in Spanish)
make serve-flasher
```

The first run clones [dm32-web-cps-flasher](https://github.com/donttellmeimcute/dm32-web-cps-flasher) at a pinned
commit into `build/web-flasher`. It is MIT licensed (RadioFoundry's web flasher, adapted by lyra XE1POC), and nothing
from it is copied into this repository. The script serves it unchanged from 127.0.0.1. Web Serial requires a secure
context, and `http://localhost` counts as one. This also works with Flatpak Chrome (`com.google.Chrome`), which
shares the host network. Serial access needs `/run/udev` exposed to the Flatpak, which is already done here.

The script changes only one response, `data/releases.json`. Each of your builds replaces the published image of its
preset:

| Build | Preset |
|---|---|
| `build/current/build/dm32/` | Full (Completa) |
| `build/current/build/dm32-multimode/` | Multimode |
| `build/current/build/dm32-dmr-fm/` | DMR + FM |

Your builds show up as version `local-<sha256 prefix>`, with a manifest made by RadioFoundry's `manifest.py` and
served from `/local-builds/`. The script reloads them on every page load, so a rebuild needs no restart.
`--image FILE --variant full` serves any other codec-less image. `--hosted-only` serves the site exactly as
published. In the flasher, choose the factory update mode route and pick the stock firmware file as the codec
source, as on the published site.

You can also skip the catalog. Under the Custom preset, choose **Use my own firmware build** and pick
`build/current/build/dm32/rfoundry_dm32.bin`. The manifest field is optional. Flatpak Chrome opens the file through
the desktop portal, so it needs no extra file access.

## Codec placement: the same bytes as the web flasher

Release manifests name the codec profile `dm32-049` (window 0x030E8000, 0x18000 bytes). That is the board's codec
id, not a requirement for the 049 file. Every supported stock build (the 048 included) goes into the same slot. The
firmware copies the code to its codec window at boot and moves the words the build's codec map lists. For the
v2026.11.28-a7528342 release image and DM32.01.L01.048, both tools produce the same result:

| | Size | SHA-256 |
|---|---|---|
| Codec slot | 95748 bytes | `13bebad9267f82acdc791eed37bcefcd8efc1df17f77abaf640d23908a1d9e14` |
| Bytes sent (0x0300C000..0x030FF603) | 996868 bytes | `92539884be66c523ee5a88e10a027164b29c624fe76596e3de6722a25b220574` |

These hashes come from two independent runs, and they match byte for byte:

- `tools/flash_dm32.py`;
- the web flasher's own `c7000.js` and `iapui.js` `factoryInstallImage`, run in Node.

`tests/test_flash_dm32.py` checks both hashes whenever the stock file is present.

## Tests

```sh
python3 -m unittest tests.test_flash_dm32 tests.test_serve_flasher -v
```

These tests never open a serial port. Instead, RadioFoundry's simulators stand in for the radio:

- update mode runs against `serial_loader.FakeBootloader`, including a damaged block that is sent again, waiting
  for update mode, another radio's loader and a silent radio;
- stub entry for the DM-32UV RAM span runs against `stubtool.FakeRFoundry`;
- the stub write runs against `stubtool.FakeRadio`, with the codec slot either kept or written.

The codec in these tests is synthetic. The tests need RadioFoundry's tools in `build/current` or
`build/radiofoundry-tools` and are skipped without them.
