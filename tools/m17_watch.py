#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Poll the debug link's m17 section and print the keys that change, with a timestamp (Ctrl-C or the time limit ends it)
import sys, time
sys.path.insert(0, '/home/hene/Documents/DM32UV/DM32-nxdn-p25/build/current/tools')
from rfoundry_debug import DebugLink
port, secs = (sys.argv[1] if len(sys.argv) > 1 else '/dev/ttyUSB0'), float(sys.argv[2] if len(sys.argv) > 2 else 60)
link = DebugLink(port, timeout=2.0)
prev, t0 = {}, time.monotonic()
while time.monotonic() - t0 < secs:
	try:
		v = link.view(['m17'])
	except Exception as e:
		print('%6.2f read failed: %s' % (time.monotonic() - t0, e), flush=True)
		time.sleep(0.5)
		continue
	ch = {k: x for k, x in v.items() if k.startswith('m17.') and prev.get(k) != x}
	if ch:
		print('%6.2f %s' % (time.monotonic() - t0, ' '.join('%s=%s' % (k[4:], x) for k, x in sorted(ch.items()))),
		      flush=True)
	prev.update(v)
	time.sleep(0.3)
