# Morse on the DM-32UV

`CONFIG_CW` enables an experimental RF-envelope Morse reader and local practice. It is disabled by default. The tool does not add modes to the codeplug's channel records. The send-over-FM function is experimental and needs checking on a physical DM32.

## Receive

Select a 12.5 kHz (Narrow) or 25 kHz (Wide) FM channel or VFO and open the Morse tool. Set the other station's speed between 5 and 40 WPM. The radio task samples the FD6818 RSSI every 10 ms and uses a −105 dBm threshold with 6 dB of hysteresis. Read the text that appears while the carrier is keyed. Thresholds, RF coverage, selectivity and effective speed on the radio are still pending physical measurement.

The tool can recover characters from a pulsed A1A carrier based on energy changes. It can also respond to other pulsed signals whose timing matches Morse. The text stays visible until you start another reading. Stopping the reading returns the radio to its usual power-save cycle. The first PTT press while the tool is open stops the reading or practice without transmitting.

Monitor Scan can look for the same pattern in its verification window. At least two consecutive characters and four valid marks are required. A match identifies a **Morse-compatible envelope**. It does not identify the transmitter, nor does it by itself prove that it is A1A.

## Local practice

You can listen to CQ, the name or callsign configured on the radio, 73 and compatible text through the speaker. Set the tone between 400 and 1000 Hz. When the local key is armed, the Monitor button keys the tone and a continuous press is limited to two seconds. These controls use the local PCM generator. When practice is closed, PTT, VOX and APRS wait for the speaker buffers to drain.

## Sending Morse over RF (experimental FM/F2A)

With the radio idle on a 12.5 or 25 kHz FM channel or VFO that allows TX, open Tools → Morse, stop decoding or practice, and set Speed and Sidetone. Select Send CQ (FM), Send callsign (FM), Send 73 (FM) or Send message (FM) (if the editor is available). Play and Practice key remain local. PTT or leaving the tool cancels the send. The channel's TX frequency, bandwidth and power are used, without CTCSS/DCS. The HRC7000 generator holds an FM carrier and keys the tone without returning the microphone in the gaps. The normal TX checks and the TOT are respected, with an independent 120-second limit.

This is not A1A: an FM receiver can hear the Morse, but the existing RSSI decoder does not decode the tone of a constant FM carrier. Automatic FM tone decoding requires an additional audio path. Before radiating, check frequency, deviation, timing, cancellation and return to RX into a 50 Ω load and attenuator.

## What is known about the hardware

The RadioFoundry documentation shows the FD6818 AF output connected to the HR_C7000 audio input. `PHASE_OUT` exposes phase extremes of the AF path, not a coherent I/Q stream. The APRS path provides already demodulated audio. None of those paths establishes a recoverable BFO or allows testing CW receive filters narrower than the FM path used here. The C-SKY processor could filter coherent samples if a documented path delivered them.

The existing SFR/hotspot ID transmits a Morse tone over an FM carrier. Adding A1A requires verifying an unmodulated carrier path, PA switching and ramps, PLL settling time and the spectrum at the mark edges. The FM sending and local practice in this change do not activate that A1A path.

- [RadioFoundry · DM-32UV hardware](https://radiofoundry.org/docs/spec/hardware-dm32)
- [RadioFoundry · SFR repeater and its identification](https://radiofoundry.org/docs/spec/sfr)

## Software validation

After preparing the RadioFoundry tree, run `make -C tests/host radioCoreTestCw` and `./tests/host/radioCoreTestCw`. The test feeds simulated RSSI to the radio task at 5, 20 and 40 WPM, checks reception at both bandwidths and that a constant carrier yields no evidence, exercises hysteresis and dropped samples, and verifies local PCM output, cancellation and the absence of TX calls during reception and practice. It includes cases for simulated FM sending, cancellation, and rejection for RX Only or inhibited TX. The built-in tests must pass in CI before the change is merged.
