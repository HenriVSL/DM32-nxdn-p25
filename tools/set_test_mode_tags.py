#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Tag channel 89 as P25 conventional (kind 2), and 90 and 96-101 as M17 (kind 7), transmit allowed
# (docs/spec/channel-modes.md, p25-codeplug.md 2, m17.md 5). The M17 channels' destinations are M17Gateway commands
# (/home/hene/Documents/hotspot/docs/m17-gateway.md): ECHO, INFO, UNLINK, a 9-character reflector and module to link, and the
# reflector's #PARROT (needs firmware with '#' addresses)
import struct, sys, time
sys.path.insert(0, '/home/hene/Documents/DM32UV/DM32-nxdn-p25/build/current/tools')
from rfoundry_debug import DebugLink, CPKV_CH_TAG, TAG_TX
port = sys.argv[1] if len(sys.argv) > 1 else '/dev/ttyUSB0'
link = DebugLink(port)
p25 = struct.pack('<BHHBH', 0, 0x8000 | 0x293, 0x8000 | 0x293, 0, 0)	# normal squelch, NAC 293 both ways, clear
def m17(dst):
	return bytes([0]) + dst.encode().ljust(9)			# CAN 0, then the destination
tags = ((89, 2, 'P25 TEST', p25), (90, 7, 'M17 TEST', m17('ALL')), (96, 7, 'M17 ECHO', m17('ECHO')),
	(97, 7, 'M17 INFO', m17('INFO')), (98, 7, 'M17 UNLINK', m17('UNLINK')), (99, 7, 'M17 642 A', m17('M17-642 A')),
	(100, 7, 'M17 M17 C', m17('M17-M17 C')), (101, 7, 'M17 PARROT', m17('#PARROT')))
for ch, kind, name, params in tags:
	rec = DebugLink.tag_record(kind, 0xFF, name, TAG_TX, params=params)
	link.cpkv_set(CPKV_CH_TAG + ch - 1, rec)
	back = link.cpkv_get(CPKV_CH_TAG + ch - 1)
	print(ch, name, 'kind', kind, rec.hex(' '), 'read back ok' if back == rec else 'MISMATCH ' + back.hex(' '))
