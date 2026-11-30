# DM32-nxdn-p25 — NXDN-P25-DM32 multimode for the Baofeng DM-32UV

[![Gift me a radio on Throne](https://img.shields.io/badge/Throne-Gift%20me%20a%20radio-ff69b4?style=for-the-badge)](https://throne.com/lyraarsgoetia) [![Support me on Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20me-ff5e5b?style=for-the-badge&logo=ko-fi&logoColor=white)](https://ko-fi.com/lyraarsgoetia)

**Want firmware for your radio?** Gift it from my wishlist and I'll port it: **<https://throne.com/lyraarsgoetia>**

Join my Telegram group <https://t.me/+fGNVb8mR-eliYmMx>

Open firmware for the **Baofeng DM-32UV** with **DMR, P25, NXDN48, NXDN96, M17, YSF and D-STAR**.
The VFO receives **broadcast FM** above 88 MHz and below 108 MHz. To listen to **105.7 MHz**,
type **1 0 5 7** and press **OK**. It works with **RX past bands** disabled. AM reception starts at 108 MHz.
From **66 to 88 MHz** inclusive, analog FM can be received with 12.5 or 25 kHz bandwidth in the VFO and in stored channels. Its sensitivity on the DM-32UV still needs testing. Since 17 November 2026 it builds on current
[RadioFoundry](https://github.com/RadioFoundry/RadioFoundry) (commit `e89121e9`), which already includes P25 and NXDN, plus
this branch's changes in [`integration/current/base.patch`](integration/current/base.patch). It derives from
[Open25-DM32](https://github.com/tylerwatt12/Open25-DM32) (tylerwatt12). It is maintained by **lyra XE1POC**.

> Experimental firmware. Use it at your own risk, only on frequencies you are licensed for, and with a backup of your radio.
>
> **About AES-256:** only for commercial / Part 90 systems authorized to encrypt. Do not use it on amateur radio bands: the amateur service is in the clear, even with a license.

## Digital modes

| Mode | Available in the official build |
|---|---|
| DMR | Conventional Tier II and trunked Tier III with RX and TX |
| P25 | Phase 1 conventional and trunked with RX and TX |
| NXDN48 | 4 800 bit/s, 6.25 kHz channel, conventional and Type-C trunking |
| NXDN96 | 9 600 bit/s, 12.5 kHz channel, conventional and Type-C trunking |
| M17 | Codec 2 voice, CAN and destination selection. Experimental |
| YSF | System Fusion V/D-1, DN and VW |
| D-STAR | DV simplex in the VFO and in memories. Saving verified in software, RF testing pending |

## Programming with CHIRP

The community shares a beta driver for [PocketCHIRP](https://pocketchirp.com)
and [desktop CHIRP](https://chirpmyradio.com).

- **Latest driver (November 29, 2026):** [`pc_dm32uv_multimode.py`](https://github.com/user-attachments/files/35578823/pc_dm32uv_multimode.py), posted by @mjwgeek in [issue #152](https://github.com/donttellmeimcute/DM32-nxdn-p25/issues/152). The PocketCHIRP update is pending release by its author.
- **Previous version:** [driver with the name fix](https://github.com/donttellmeimcute/DM32-nxdn-p25/issues/116#issuecomment-7207860534), prepared with firmware `8ec4a85d`.

In desktop CHIRP, enable developer mode (Help → Developer Mode) and load the Python file with File → Load Module. Look for the **PC-DM-32UV Multimode** model. The updated driver is an external contribution and has not yet been validated in this repository with the current firmware. Keep a copy of the codeplug and test reading first, before writing to the radio.

## Satellite tracking

Choose the **P25 + NXDN + YSF + Satellite** firmware (`modes-p25-nxdn-ysf-satellite`). It includes pass
prediction and Doppler correction on FM. This variant frees RAM by omitting M17 and D-STAR. Install the TLEs with the
[RadioFoundry client](https://github.com/RadioFoundry/RadioFoundry/blob/e51c5e81cdfc8af8c03f47c6c974d6fe14153e40/docs/user/18-satellite.md)
and open **Tools → Satellite**. The calculation uses the GPS position and UTC time, or a fixed position and a
valid time reference.

## RSSI graph

Open **Menu → Tools → RSSI Graph** to see the strength in dBm of the tuned frequency,
even with the squelch closed. **Up/Down** changes the window between 2, 5, 10, 20 and 30 seconds.
**OK** toggles between a fixed scale (−150 to −30 dBm) and auto scale. The fixed scale keeps the reference
while turning a directional antenna. Gaps mean a receiver reading was missed.

## Monitor Scan and experimental Morse

Monitor Scan steps through a VHF/UHF grid, uses RSSI to decide
when to try the decoders, and keeps the radio receive-only.
You can stop on a result, listen to it, and save the frequency
as an RX Only channel. From the VFO, open the quick menu and press **#** to
open **Signals → Nearby scan**. Select **Digital** to search for DMR,
NXDN, YSF and the other digital modes enabled in the build.

The Morse tool decodes pulses from the RF envelope and lets you
practice on the speaker with text, CQ, the callsign and 73. In the flasher's **Custom
Modes** you can enable Monitor Scan, Morse or both together with the
digital modes of Full, Multimode or DMR + FM. The three standard profiles
start with both options off. On-board testing is still pending.
See [configuration, validation and RF limits](docs/monitor-scan-cw.md).

## Status (24 November 2026)

The most recent installable release is in [Releases](../../releases); the flasher syncs the image published by CI. Host tests are no substitute for an acoustic or RF measurement.

| Feature | Status |
|---|---|
| Base | RadioFoundry `e89121e9`, installed and booting on the author's radio, plus `integration/current/base.patch`. Includes the P25/NXDN TX deviation measured on the HR_C7000 (RadioFoundry #644) |
| Quick digital selectors | In the **Quick menu**, **Code** edits NAC/RAN/DG-ID; **TG** enters the P25/NXDN talkgroup and **Dest** edits the YSF destination. These are temporary changes until the channel is saved |
| Zone scan | **Tools › Zone Scan Speed** sets the dwell on inactive channels down to 25 ms; the acquisition time of a digital signal and the hang time of a call are not shortened |
| P25/VW voice level | PCM input to the IMBE encoder calibrated to ×4 (12 dB) with saturation, not overflow; host test for gain and limits. Over-the-air acoustic comparison pending |
| Dual watch | The third DMR row picks a representation that keeps the full color code next to the PTT indicator; port of RadioFoundry #856 and its follow-up, with `uiSim --layout` at 0 problems |
| DMon in NXDN dual watch | Each channel keeps its own digital monitor when alternating; Monitor press and release act on the selected slot even if the dwell switches to the other one, and changing channel/VFO clears the latch. Host regression with two NXDN96 channels, 500 alternations and a B→A jump between press/release. The noise in [#65](../../issues/65) is still pending an acoustic test on the radio |
| YSF | V/D-1, DN and VW, DG-ID, Group/CQ destination and callsign metadata. RX selects AMBE or IMBE according to the received `DT`, even if TX is configured for the other mode, and restores the TX path when done; cross host regression with PCM frames and PTT. Confirmation with Pi-Star/radio still missing in [#64](../../issues/64) |
| DMR ARC4 | Motorola Enhanced Privacy (ALG `0x21`, 5-byte key) on TX/RX and late entry. Host tests and [a user's interoperability report](../../issues/28#issuecomment-7068964195) |
| NXDN96 over the air | DSD+ syncs and decodes NXDN96 calls from this firmware (18 Nov, 13:45: TG 91, RID 321, RAN 22, voice frames flowing) |
| NXDN48/NXDN96 trunking (Type-C) | **New** (`nxdn-trunking.patch`). An NXDN channel with *Trunking* (or the NXDN VFO) camps on the control channel (its RX frequency), decodes the CAC and follows `VCALL_ASSGN` assignments for its group, all-calls and those for its unit ID (or all groups). **With TX**: it registers (`REG_REQ`) and on PTT requests a voice channel (`VCALL_REQ`, Long CAC on the channel's TX frequency); once assigned it transmits on RTCH on the voice channel's input frequency. Frequencies via DFA (`SITE_INFO`, OFN/IFN) or via a linear plan base + number × spacing. **Radio**: *Trunking* row (Off/Group/All groups) in the channel editor and tile 9 *Trunk* in the NXDN VFO quick menu (`?` not registered, `*` on a voice channel). **Web CPS**: Trunking, All groups, plan base and spacing. Host tests (CAC and Long CAC, registration, request, queue, reject, grant, UI flows). CAC encoding identical to DSD-FME; Long CAC and messages per SDRTrunk. **Not tested against a real NEXEDGE/Type-C site**: use it only on an authorized system. Details in the patch's `docs/spec/nxdn-trunking.md` |
| NXDN TX | KN4SWB's service monitor measured 19.3 % FSK error and 993 Hz symbol deviation (nominal 1050 Hz) at 441.1125 MHz. **All-call ported:** a channel without a talkgroup now transmits an all-call destination (`e6c105f`, `fix_dst()` in the NXDN engine, with a host test). **40 Hz not portable:** the candidate fix (`d30230a`, `.flat_tx_hpf_hz = 40` on the flat audio tap of the old series) has no equivalent in this build — NXDN TX goes through the HR_C7000's native 4FSK engine and the TX RAM carries symbols, not audio, so there is no high-pass to pre-compensate (`3e83541`, documented in `docs/spec/nxdn.md`). Gain and deviation are left untouched. KN4SWB re-measurement pending |
| Per-channel mode | **Mode** row on each channel with FM, AM, DMR, P25, NXDN 4800, NXDN 9600, YSF, M17 and D-STAR. |
| AM | Dedicated AM channel type, RX only, on any frequency the receiver tunes (e.g. airband) |
| Extended receive | Enabled by default. RX only outside the TX bands |
| Digital monitor (DMon) | On P25 and NXDN: hears calls from any talkgroup, NAC or RAN on the channel. The popup follows the state published by the radio; `uiFlowTest` exercises the real radio→UI ordering |
| DMR AES-256 | Motorola format (FID `0x10`, ALG `0x25`, key ID 1–255). Compatible in both directions with the stock DM‑32UV on group calls, simplex and through a repeater, according to the [over-the-air tests of `01da5d26`](https://github.com/donttellmeimcute/DM32-nxdn-p25/issues/40#issuecomment-7021512953) |
| P25 AES-256 | TIA-102.AAAD-A format (ALGID `0x84`, 16-bit KID). The keystream matches OP25's for a reference key and MI. **Not tested against Motorola or other brands** |
| NXDN AES-256 | NXDN TS 1-D standard format (cipher 3, KID 0-63, VCALL_IV). Matches the standard's 32 test vectors bit for bit. Late entry: decrypts from the next session (up to 1.3 s). **Not tested against Icom or Kenwood** |
| DMR Tier III | Mobile station, enabled by default (`CONFIG_DMR_TRUNK`, `CONFIG_DMR_TRUNK_TX`): control channel, registration, group and private calls, short data (RadioFoundry). Not tested on a real system |
| P25 trunking | Phase 1, enabled by default (`CONFIG_P25_TRUNK`): control channel, call following and **trunked TX** (registration, affiliation, voice channel request on PTT) when the channel allows TX, has a unit ID and TG, and the system is not *listen only* (RadioFoundry). Not tested on a real system |
| Motorola-style talk permit tones | DMR: the MOTOTRBO chirp (four quick notes). P25 and NXDN: the ASTRO 25 talk permit (three 910 Hz beeps) before transmitting. Turn them off in Settings › Sound › Talk permit tone. The first DMR PTT after NXDN, FM or P25 no longer goes out without voice: on its first block the voice takes back the speaker route the talk permit tone had left on (fix 0043 had been lost when changing base; `3f1c173`, covered by `ambeVoiceTest` on host). **Over-the-air confirmation pending** for that first PTT |
| APRS, GPS, hotspot | The KISS TNC uses the programming cable at 115200 baud with **Tools → APRS → KISS on USB**. To receive AX.25, tune the configured APRS frequency in FM. AFSK TX separates the analog microphone from the tones, and RX releases the audio before leaving the APRS channel. Validated in software. Physical testing of this build still missing. |

## Base change: what is lost and what to do

The previous version (`ce281744`) was a patch series on top of an older RadioFoundry. This one replaces it. For now,
the following is lost:

| Before | Now |
|---|---|
| Four AES keys in EEPROM (`0x7C00`) and the per-channel key in byte `0x32` | Keys go in the codeplug keyring (web CPS, Radio tab). **Reload your keys** after updating and check the channels that had AES |
| P25 Phase 2 (TDMA) | Not available. (P25 trunked TX came back with the current base: see the status table) |
| Per-channel DMR AES-256 (byte `0x32`) | Per-channel selection in the editor and on the radio. **Radio default** uses the general privacy setting |
| «Rosa» (pink) theme, free-text DMR messages | The Rosa theme is back as the Kawaii layer (`CONFIG_UI_KAWAII`, `7c972f0`): light pink theme across the whole UI. The default boot screen is text only (radio, version and the CPS boot text; see [docs/boot-screen.png](docs/boot-screen.png)); a startup image loaded from the web CPS still replaces it. The old series' free-text DMR messages are still out; what this base brings is RadioFoundry's DMR SMS/TMS |

On the author's radio, updating from the previous version kept channels and calibration. Always make the backup
the flasher offers. The previous patch series remains in `integration/radiofoundry/` and `docs/` as history; it is no longer built.

## Hotspots, repeaters and other radios

The **TX** NAC/RAN must match the other equipment's; Pi-Star uses NAC 293 and RAN 1. NXDN 4800 is Icom's «VN»
(6.25 kHz). If the hotspot needs an offset of hundreds of Hz, correct the radio in **Settings › Advanced › Freq adjust**.

A unit with a faulty power switch or a dead speaker still makes a good dedicated DMR hotspot: see
[docs/radio-as-hotspot.md](docs/radio-as-hotspot.md) (power switch bypass: bridge the **BAT** and **SW** pads on the
main board).

To change the talkgroup without editing the codeplug, open **Quick menu › TG** on the P25 or NXDN channel and enter the ID with the keypad or the arrows; on YSF, **Quick menu › Dest** edits the destination callsign. **Quick menu › Code** changes NAC, RAN or DG-ID depending on the mode. These values are temporary; use **Save channel** if you want to keep them.

### DMR AES-256 with the stock firmware

1. In the Baofeng CPS, open **Digital Encrypt Systems** and look up the 32-byte **AES256** key and its number in the **Encryption ID** column. Use the full 64-hex-character value from the key editor. The grid may hide the first eight.
2. In the web CPS, open **Radio → AES-256 keys**, enter the same value for **DMR** with that **key ID** and select it on each channel that uses it. For example, a key in row **No. 1** with **Encryption ID 4** must end up as **ID 4**.
3. Save the codeplug and check a call in each direction with the same talkgroup, CC and timeslot. For this procedure both radios must use AES-256. For AES-128, select the **DMR AES-128** type and a 32-hex-digit key on both radios ([#47](../../issues/47)). **ARC4** uses a 5-byte Motorola DMR key ([#28](../../issues/28)).

The stock backup importer requires reloading and assigning the keys manually. The location of the **Encryption ID** in the `.data` file is still to be confirmed. [Interoperability report and backup format](../../issues/42)

On DMR, AES protects the voice. SMS/TMS and LRRP data are transmitted in the clear. Source and destination identifiers, including the talkgroup, and the position sent as GPS Info remain visible in the signaling. [Data encryption tracking](../../issues/70).

## Install

**Selecting an AES-256 key per channel.** Load the keys in **Radio → AES-256 keys** in the
web CPS. Open a conventional DMR, P25 or NXDN channel and select the ID in its AES-256 field.
You can also pick it with the arrows in **Channels → Edit channel → AES-256 key** on the DM32
and hold **OK** to save. Each mode shows the IDs from its keyring. DMR allows **Radio
default**, which uses the general privacy setting. P25 and NXDN allow **Off**.

1. Use the **web flasher**: <https://donttellmeimcute.github.io/dm32-web-cps-flasher/> (desktop Chrome or Edge, Web Serial), or download the codec-free `.bin` image from the latest [release](../../releases). The flasher receives the version published by CI; if it still shows the previous one, wait for it to sync or download the `.bin` directly from GitHub.
2. Put the radio in update mode: with it off, hold **PTT + SK1** while turning it on (green LED).
3. The flasher makes a backup, takes the AMBE codec from your own radio (or from the stock firmware file you choose) and installs it together with the firmware.

**About AMBE:** the AMBE+2 codec (DMR and NXDN voice) belongs to DVSI and Baofeng. **It is not distributed here**: neither the release nor the repository contains it. It only passes between your radio, your files and your browser. Without it, FM, AM and P25 (free IMBE) work; DMR and NXDN need your radio's codec.

If you need the original file, Baofeng offers the [official DM-32UV v1.01.048 firmware (ZIP)](https://baofeng.s3.amazonaws.com/Baofeng_DM-32UV_Firmware_v1.01.048.zip), linked from its [downloads page](https://www.baofengradio.com/pages/download). The flasher recognizes that ZIP in the original firmware selector. There is no standalone AMBE download hosted by this project. [DVSI's public license, section 2.3](https://www.dvsinc.com/papers/DVSI%20End%20User%20Product%20Liceanse%20Agreement.pdf), requires written consent to distribute its software to third parties; we do not have that permission.

## Experimental D-STAR DV

Select **D-STAR** in **Channels → Edit channel → Mode** and hold **OK** to save.
In the VFO it can be chosen in **Quick menu → Mode**. In the [web CPS](https://donttellmeimcute.github.io/dm32-web-cps-flasher/codeplug/),
open a channel, choose **D-STAR** in **Mode** and write the codeplug. For NXDN, the editor's **Speed** option lets you
choose 4800 or 9600 bit/s.

Set your callsign in **Settings → My radio → Radio name**. For an external hotspot,
set `RPT1` and `RPT2` on the D-STAR channel in the CPS. For simplex, put the same frequency on RX and TX.
See [how to set up D-STAR and test echo](docs/dstar-experimental.md#external-hotspot).

## Build

Linux (or WSL) with the C-SKY toolchain (`tools/bootstrap_toolchain.sh` and `tools/bootstrap_newlib.sh`, see [docs/build.md](docs/build.md)):

```sh
python3 tools/build_current.py      # build/current: RadioFoundry e89121e9 + integration/current/*.patch
make -C build/current/tests/host voiceCipherTest nxdnEngineTestAes p25EngineTestAes
```

The image ends up in `build/current/build/dm32/rfoundry_dm32.bin`. Encryption details: `docs/spec/air-encryption.md` inside the `build/current` tree.

The flasher offers **Full**, **Multimode** (FM, DMR, P25, NXDN and YSF) and **DMR + FM**. All three keep APRS.
To build one of them, use `--variant full`, `--variant multimode` or `--variant dmr-fm`. The reduced variants
end up in `build/current/build/dm32-<variant>/rfoundry_dm32.bin`.

For a custom combination, repeat `--without` with the modules you want to leave out. For example,
`python3 tools/build_current.py --without m17 --without dstar`. The available modules are listed with `--help`.
If you leave out P25, D-STAR is also left out. If you leave out P25, NXDN and YSF, M17 is also left out.
MDC-1200 uses the APRS AFSK modulator and is left out when you disable APRS.
Install the image with **Use my own firmware build** in the flasher.

The default DM-32UV build disables the HTTP status server and the DMR SFR repeater to recover RAM.

The versions offered by the flasher include 220 to 230 MHz bench TX via manual PTT in narrow FM.
The firmware limits the drive and checks PLL lock. Use a 50 Ω dummy load to measure the
RF output. The local option `--bench-tx-1p25m` generates an image with a bench name in
`build/current/build/dm32-bench-1p25m/rfoundry_dm32.bin`.
The PA is outside its factory-calibrated range on this band. In Mexico, the CNAF allocates 220 to 225 MHz
to the amateur service and, from 225 MHz, to fixed and mobile. [Cuadro Nacional de Atribución de Frecuencias](https://www.ift.org.mx/sites/default/files/c-erro-06-cnaf_06-22_version_accesible.pdf)

If you use `--tree`, choose a dedicated, empty directory the first time. When rebuilding in that directory,
the tool resets the base commit and removes untracked files outside `build/`.

**Automatic build and release:** every commit to `main` runs the host tests and publishes the codec-free
variants, their manifests and `SHA256SUMS` in the same release. It then requests a flasher sync if
`FLASHER_TOKEN` is configured. The workflow uses source code and the C-SKY toolchain.

## Support the project

Want support for another radio? If you gift me one from my wishlist, I can make firmware for it:
**<https://throne.com/lyraarsgoetia>**

You can also support development of the firmware and the flasher on Ko-fi: **<https://ko-fi.com/lyraarsgoetia>**

Supporting on Ko-fi or gifting a radio supports my development time. The firmware is free and open (GPL-3.0-or-later): supporting does not buy the firmware, early access, or the AMBE codec. AMBE is not distributed here and still comes from your own radio.

## Credits and license

- Original **Open25-DM32**: tylerwatt12 (KD8ZMM). You can support his work on [GitHub Sponsors](https://github.com/sponsors/tylerwatt12?metadata_project=open25-dm32) or [Ko-fi](https://ko-fi.com/kd8zmm).
- **RadioFoundry**: The RadioFoundry Authors (MIT; notices kept in the patch).
- Mode row with AM, extended receive, DMon on P25/NXDN, AES-256 on DMR/P25/NXDN, Motorola-style talk permit tones and the
  previous series: **lyra XE1POC**.

The project is distributed under [GPL-3.0-or-later](LICENSE) unless a file states otherwise (RadioFoundry code is MIT). Provenance of each source: [docs/licenses.md](docs/licenses.md).

---

## English summary

Open firmware for the Baofeng DM-32UV with DMR (Tier II and Tier III), P25 Phase 1, NXDN48/NXDN96,
M17, YSF (V/D-1, DN and VW), D-STAR DV simplex, FM and AM receive. D-STAR is available in the VFO and stored
channels. M17 and D-STAR are experimental. The build includes AES-256 voice on DMR (Motorola layout, verified with stock DM-32UV firmware), P25
(TIA-102.AAAD-A layout, matches OP25's keystream) and NXDN (matches the NXDN TS 1-D test vectors), plus Motorola ARC4 on DMR. Since 2026-11-17 it builds on [RadioFoundry](https://github.com/RadioFoundry/RadioFoundry)
(`e89121e9`) plus `integration/current/*.patch`; the old patch series no longer builds. Quick Code/TG/Dest selectors cover P25, NXDN and YSF. YSF RX follows the received VW/AMBE data type and restores the configured TX voice path (host-tested); Pi-Star and on-radio confirmation remain open in #64. The dual-watch DMR row keeps the complete color code beside the PTT pill (RadioFoundry #856). Motorola-style talk permit tones. DMR PCM recovery after NXDN/FM/P25 is host-tested (`3f1c173`); hotspot wake-up and on-air confirmation remain open in #62. DSD+ decodes NXDN96 calls from this firmware (18 Nov: TG 91, RID 321, RAN 22). A talkgroup-less NXDN channel now transmits all-call (`e6c105f`). The 40 Hz NXDN TX pre-compensation (`d30230a`) has no equivalent in this build — NXDN TX goes through the HR_C7000 native 4FSK slot engine, not an audio path — so it was documented as not portable (`3e83541`), not ported. The current build supports P25 Phase 1 trunking TX. Reload AES keys when migrating from the older patch series. The pink theme is back as the Kawaii layer (`7c972f0`). Releases ship the image **without** the proprietary AMBE
codec; the [web flasher](https://donttellmeimcute.github.io/dm32-web-cps-flasher/) takes it from your own radio.
DMR AES-256 group calls were verified over the air in both directions with stock Baofeng DM-32UV firmware, on simplex and through a repeater. In Baofeng CPS, **Encryption ID** is the on-air key ID. Use that ID and the same full 32-byte key when entering the key manually in the web CPS. [Interoperability report](../../issues/42)

DMR AES protects the voice payload. SMS/TMS and LRRP data are transmitted in the clear. Source and destination IDs, including the talkgroup, and location sent as GPS Info remain visible in DMR signaling. [Packet data encryption tracking](../../issues/70).

GPL-3.0-or-later, RadioFoundry code MIT.

**MDC-1200 ID on FM channels:** an FM channel can send its 4-digit hex unit ID when a transmission starts,
ends or both, and can decode the IDs it receives (shown under the signal meter, then as the last ID heard). The settings
are per channel (ID type, Send ID, Own ID, Decode IDs on the radio; the web CPS and CSV carry the same fields). It is
three patches on top of the others, `integration/current/mdc1200-ptt-id.patch`, `mdc1200-decode.patch` and
`mdc1200-editor.patch` (firmware only for the first two; the third changes only `site/`), and off unless built with
`CONFIG_MDC1200=y`. `tools/build_current.py` builds it in by default; `python3 tools/build_current.py --no-mdc1200` leaves it
out. Tested on a DM-32UV against Motorola and Kenwood radios.

**Support:** want firmware for another radio? Gift one from my wishlist and I can port it:
<https://throne.com/lyraarsgoetia> · Support development on Ko-fi: <https://ko-fi.com/lyraarsgoetia>
Donations support development time. The firmware is free (GPL-3.0-or-later): supporting does not buy the firmware, early access, or the AMBE codec, which is not distributed here and still comes from your own radio.

### Optional PINs on the DM-32UV

In **Settings → My radio** you can enable each protection separately. Both are off by default.

- **Power-on PIN.** Choose four digits. The radio asks for them before starting normal operation. If you were already using a six-digit PIN, it keeps working after updating. When you change it, the new one will be four digits.
- **CPS read PIN.** Choose six digits. When you press **Read from radio** in the compatible web editor, enter them on the computer. Changing or removing this PIN asks for the current one on the radio. To write, or to use an older CPS with the protection active, unlock programming from the radio.
