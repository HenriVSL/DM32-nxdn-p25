# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/serve_flasher.py: the local build takes its preset's place in releases.json and is served with a manifest
RadioFoundry's manifest.py accepts; everything else is served as it is, from 127.0.0.1. No flasher clone and no
network: a stand-in site in a temporary folder. Needs RadioFoundry's tools (as tests/test_flash_dm32.py)."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import struct
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('serve_flasher', ROOT / 'tools/serve_flasher.py')
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)
fd = sv.fd


class Serve(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		try:
			cls.tools = fd.Tools(fd.find_tools(os.environ.get('RFOUNDRY_TREE'), fetch=False, log=lambda *a: None))
		except fd.FlashError as e:
			raise unittest.SkipTest(str(e))

	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		d = Path(self.tmp.name)
		self.site = d / 'site'
		(self.site / 'data').mkdir(parents=True)
		(self.site / 'flash').mkdir()
		(self.site / 'flash/index.html').write_text('<html>flasher</html>')
		hosted = [{'board': 'dm32', 'variant': 'full', 'version': 'hosted', 'git_time': 100, 'image': 'firmware/x.bin'},
		          {'board': 'dm32', 'variant': 'multimode', 'version': 'hosted', 'git_time': 100, 'image': 'firmware/y.bin'}]
		(self.site / 'data/releases.json').write_text(json.dumps({'releases': hosted}))
		self.tree = d / 'tree'
		build = self.tree / 'build/dm32'
		build.mkdir(parents=True)
		rng = random.Random(3)
		app = bytearray(rng.getrandbits(8) for _ in range(40000))
		struct.pack_into('<II', app, 0, 0x0300C0C1, 0x12345678)
		app[0x800:0x80C] = b'RadioFoundry'
		self.app = bytes(app)
		(build / 'rfoundry_dm32.bin').write_bytes(self.app)
		builds = sv.LocalBuilds(self.tools, self.tree)
		self.server = ThreadingHTTPServer(('127.0.0.1', 0), sv.make_handler(self.site, builds, False))
		threading.Thread(target=self.server.serve_forever, daemon=True).start()
		self.base = 'http://127.0.0.1:%d/' % self.server.server_address[1]

	def tearDown(self):
		self.server.shutdown()
		self.server.server_close()
		self.tmp.cleanup()

	def get(self, path):
		with urllib.request.urlopen(self.base + path) as r:
			return r.read()

	def test_local_build_replaces_its_preset(self):
		cat = json.loads(self.get('data/releases.json?check=1'))['releases']
		self.assertEqual([(r['variant'], r['version'] == 'hosted') for r in cat], [('full', False), ('multimode', True)])
		rel = cat[0]
		self.assertEqual(rel['sha256'], hashlib.sha256(self.app).hexdigest())
		self.assertGreater(rel['git_time'], 100)		# preferred over the catalog the page also loads from GitHub
		img, man = self.get(rel['image']), json.loads(self.get(rel['manifest']))
		self.assertEqual(img, self.app)
		self.assertEqual(man['variant'], 'full')
		self.assertEqual(man['image']['sha256'], rel['sha256'])
		self.assertEqual(self.tools.mf.verify(man, img, 'dm32').id, 'dm32')
		self.assertEqual(self.get('flash/index.html'), b'<html>flasher</html>')

	def test_a_rebuild_is_picked_up(self):
		first = json.loads(self.get('data/releases.json'))['releases'][0]['sha256']
		p = self.tree / 'build/dm32/rfoundry_dm32.bin'
		p.write_bytes(self.app[:-4] + b'\x01\x02\x03\x04')
		os.utime(p, ns=(p.stat().st_atime_ns, p.stat().st_mtime_ns + 10 ** 9))
		second = json.loads(self.get('data/releases.json'))['releases'][0]['sha256']
		self.assertNotEqual(first, second)

	def test_a_broken_build_falls_back_to_the_published_image(self):
		(self.tree / 'build/dm32/rfoundry_dm32.bin').write_bytes(b'\xFF' * 4096)
		cat = json.loads(self.get('data/releases.json'))['releases']
		self.assertEqual([r['version'] for r in cat], ['hosted', 'hosted'])

	def test_nothing_outside_the_site(self):
		with self.assertRaises(urllib.error.HTTPError):
			self.get('local-builds/nothing.bin')
		with self.assertRaises(urllib.error.HTTPError):
			self.get('../tree/build/dm32/rfoundry_dm32.bin')


if __name__ == '__main__':
	unittest.main()
