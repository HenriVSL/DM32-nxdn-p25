#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Tag channel 89 as P25 conventional (kind 2) and 90 as M17 (kind 7), transmit allowed (docs/spec/channel-modes.md,
# p25-codeplug.md 2, m17.md 5)
import struct, sys, time
sys.path.insert(0, '/home/hene/Documents/DM32UV/DM32-nxdn-p25/build/current/tools')
from rfoundry_debug import DebugLink, CPKV_CH_TAG, TAG_TX
port = sys.argv[1] if len(sys.argv) > 1 else '/dev/ttyUSB0'
link = DebugLink(port)
p25 = struct.pack('<BHHBH', 0, 0x8000 | 0x293, 0x8000 | 0x293, 0, 0)	# normal squelch, NAC 293 both ways, clear
m17 = bytes([0]) + b'ALL'.ljust(9)					# CAN 0, broadcast
for ch, kind, name, params in ((89, 2, 'P25 TEST', p25), (90, 7, 'M17 TEST', m17)):
	rec = DebugLink.tag_record(kind, 0xFF, name, TAG_TX, params=params)
	link.cpkv_set(CPKV_CH_TAG + ch - 1, rec)
	back = link.cpkv_get(CPKV_CH_TAG + ch - 1)
	print(ch, name, 'kind', kind, rec.hex(' '), 'read back ok' if back == rec else 'MISMATCH ' + back.hex(' '))
