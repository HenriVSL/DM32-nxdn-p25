# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/flash_dm32.py without a radio: RadioFoundry's own simulated update mode loader (serial_loader.FakeBootloader),
simulated running RadioFoundry (stubtool.FakeRFoundry) and simulated stub radio (stubtool.FakeRadio) stand in for the
cable. The codec is synthetic (random bytes laid out like Baofeng's 048 file); with the real stock file present
(DM32_STOCK, or the path below) the merge is also checked against the hashes the web flasher's own JavaScript produced.

Needs RadioFoundry's tools at the pinned commit (build/current, build/radiofoundry-tools or RFOUNDRY_TREE): run
python3 tools/flash_dm32.py --help once with network access to fetch them. Skipped otherwise.
"""
import contextlib
import functools
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import random
import struct
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('flash_dm32', ROOT / 'tools/flash_dm32.py')
fd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fd)

PROFILE_048 = 'fda860febfcf1a234eed7fa73272112891074aac83746e4f8dfe224a2a700f8f'
STOCK = Path(os.environ.get('DM32_STOCK', '/home/hene/Documents/DM32UV/stock-firmware/Baofeng_DM-32UV_Firmware_v1.01.048/'
                            'DM32_L01_048_20250821.bin'))
RELEASE = Path(os.environ.get('DM32_RELEASE_IMAGE', '/home/hene/Documents/DM32UV/release-v2026.11.28-a7528342/'
                              'rfoundry-dm32-2026.11.28-a7528342.bin'))
# What the web flasher (dm32-web-cps-flasher 83c99db, static/js/flasher c7000.js + iapui.js factoryInstallImage, run in
# Node) builds from the 048 stock file, and for the v2026.11.28-a7528342 release image sends through update mode
WEB_SLOT_SHA256 = '13bebad9267f82acdc791eed37bcefcd8efc1df17f77abaf640d23908a1d9e14'
WEB_RELEASE_SENT_SHA256 = '92539884be66c523ee5a88e10a027164b29c624fe76596e3de6722a25b220574'
FLASH_OFF = 0xC000			# the application base in the program flash (stubtool APP_START)
SLOT_OFF = 0x030E8000 - 0x0300C000

T = None


def setUpModule():
	global T
	try:
		T = fd.Tools(fd.find_tools(os.environ.get('RFOUNDRY_TREE'), fetch=False, log=lambda *a: None))
	except fd.FlashError as e:
		raise unittest.SkipTest(str(e))


def app_image(n=60000, seed=1):
	rng = random.Random(seed)
	body = bytearray(rng.getrandbits(8) for _ in range(n))
	struct.pack_into('<II', body, 0, 0x0300C0C1, 0x12345678)
	body[0x1000:0x100C] = b'RadioFoundry'
	return bytes(body)


def synthetic_stock(seed=7):
	"""A stock file laid out like Baofeng's 048 (header, codec code and tables at their file offsets), random codec."""
	dc = T.codec
	real = dc.PROFILES[PROFILE_048]
	rng = random.Random(seed)
	stock = bytearray(real['size'])
	stock[:len(dc.MAGIC)] = dc.MAGIC
	stock[0xFD:0x100] = b'END'
	(caddr, clen, _), (taddr, tlen, _) = real['code'], real['tables']
	code = bytearray(rng.getrandbits(8) for _ in range(clen))
	struct.pack_into('<2I', code, 0, *dc.CODEC_SIG)
	ref = (0x40, real['code'][2] + 0x100)		# one word holding an address in the code: the map moves it
	struct.pack_into('<I', code, *ref)
	tables = bytes(rng.getrandbits(8) for _ in range(tlen))
	stock[dc.file_offset(caddr):dc.file_offset(caddr) + clen] = code
	stock[dc.file_offset(taddr):dc.file_offset(taddr) + tlen] = tables
	prof = dict(real, name='synthetic 048', code_sha256=hashlib.sha256(code).hexdigest(),
	            tables_sha256=hashlib.sha256(tables).hexdigest())
	return bytes(stock), prof, dc.synthetic_map(prof, bytes(code), refs=[ref])


@contextlib.contextmanager
def synthetic_codec(stock, prof, maps):
	with mock.patch.dict(T.codec.PROFILES, {hashlib.sha256(stock).hexdigest(): prof}), \
			mock.patch.object(T.codec.codecmap, 'load_maps', lambda: maps):
		yield


def run_main(argv, opener=None):
	out, err = io.StringIO(), io.StringIO()
	with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
		rc = fd.main(argv, opener=opener)
	return rc, out.getvalue(), err.getvalue()


class Fixture(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		self.dir = Path(self.tmp.name)
		self.cache = self.dir / 'cache'
		self.out = self.dir / 'out'
		self.image = self.dir / 'rfoundry_dm32.bin'
		self.app = app_image()
		self.image.write_bytes(self.app)
		self.stock, self.prof, self.maps = synthetic_stock()
		self.stock_path = self.dir / 'DM32_L01_048_20250821.bin'
		self.stock_path.write_bytes(self.stock)
		self.patches = [mock.patch.object(fd, 'CACHE', self.cache), synthetic_codec(self.stock, self.prof, self.maps),
		                mock.patch.object(T.loader, 'Flasher', functools.partial(T.loader.Flasher, step_timeout=0.05))]
		for p in self.patches:
			p.__enter__()
		# no real serial port in any test: opening one fails the test
		import serial
		self.no_serial = mock.patch.object(serial, 'Serial', side_effect=AssertionError('a serial port was opened'))
		self.no_serial.__enter__()

	def tearDown(self):
		self.no_serial.__exit__(None, None, None)
		for p in reversed(self.patches):
			p.__exit__(None, None, None)
		self.tmp.cleanup()

	def expected(self):
		slot, info = fd.build_slot(T, self.app, self.stock)
		return self.app + b'\xFF' * (SLOT_OFF - len(self.app)) + slot, slot, info


class DryRun(Fixture):
	def test_writes_merged_and_wrapped_images_and_opens_nothing(self):
		with mock.patch.object(T.loader, 'list_cables', side_effect=AssertionError('cables enumerated')):
			rc, out, err = run_main([str(self.image), '--stock', str(self.stock_path), '--dry-run', '--out', str(self.out)])
		self.assertEqual(rc, 0, err)
		raw, slot, info = self.expected()
		self.assertEqual((self.out / 'rfoundry_dm32_codec.bin').read_bytes(), raw)
		wrapped = (self.out / 'rfoundry_dm32_codec_BFUV32.bin').read_bytes()
		self.assertTrue(wrapped.startswith(b'BFUV32-V2') and wrapped[0xFD:0x100] == b'END' and wrapped[0x100:] == raw)
		self.assertIn(hashlib.sha256(raw).hexdigest(), out)
		self.assertIn('0x030E8000..0x%08X' % (0x030E8000 + len(slot) - 1), out)
		self.assertIn('dry run: nothing was sent', out)
		self.assertEqual(info['tag'], 48)
		self.assertEqual(len(info['relocations']), 1)

	def test_stock_file_is_remembered_then_used_without_stock(self):
		self.assertEqual(run_main([str(self.image), '--stock', str(self.stock_path), '--dry-run', '--out', str(self.out)])[0], 0)
		self.assertEqual(len(list(self.cache.iterdir())), 1)
		self.stock_path.unlink()
		rc, out, err = run_main([str(self.image), '--dry-run', '--out', str(self.out)])
		self.assertEqual(rc, 0, err)
		self.assertIn(str(self.cache), out)

	def test_stock_inside_the_zip(self):
		zpath = self.dir / 'Baofeng_DM-32UV_Firmware_v1.01.048.zip'
		with zipfile.ZipFile(zpath, 'w') as z:
			z.writestr('Firmware v1.01.048.txt', 'notes')
			z.writestr('DM32_L01_048_20250821.bin', self.stock)
		rc, out, err = run_main([str(self.image), '--stock', str(zpath), '--dry-run', '--no-cache', '--out', str(self.out)])
		self.assertEqual(rc, 0, err)
		self.assertIn('DM32_L01_048_20250821.bin', out)

	def test_without_a_codec_source_update_mode_is_refused(self):
		rc, out, err = run_main([str(self.image), '--dry-run', '--out', str(self.out)])
		self.assertEqual(rc, 1)
		self.assertIn('erases the whole application area', err)
		self.assertFalse(self.out.exists())

	def test_refusals(self):
		other = self.dir / 'other.bin'
		other.write_bytes(self.stock[:1] + b'X' + self.stock[2:])
		rc, _, err = run_main([str(self.image), '--stock', str(other), '--dry-run', '--out', str(self.out)])
		self.assertEqual(rc, 1)
		self.assertIn('not a DM-32UV stock firmware file', err)
		rc, _, err = run_main([str(self.stock_path), '--stock', str(self.stock_path), '--dry-run', '--out', str(self.out)])
		self.assertIn('is a Baofeng firmware file', err)
		big = self.dir / 'big.bin'
		big.write_bytes(app_image(SLOT_OFF + 10))
		rc, _, err = run_main([str(big), '--stock', str(self.stock_path), '--dry-run', '--out', str(self.out)])
		self.assertEqual(rc, 1)
		notrf = self.dir / 'notrf.bin'
		notrf.write_bytes(self.app.replace(b'RadioFoundry', b'SomethingEls'))
		rc, _, err = run_main([str(notrf), '--stock', str(self.stock_path), '--dry-run', '--out', str(self.out)])
		self.assertIn('does not look like a RadioFoundry build', err)
		rc, _, err = run_main([str(self.image), '--stock', str(self.stock_path), '--dry-run', '--out', str(ROOT / 'docs')])
		self.assertIn('write it under build/', err)

	def test_a_merged_image_is_taken_as_it_is(self):
		raw, slot, _ = self.expected()
		merged = self.dir / 'rfoundry_dm32_codec.bin'
		merged.write_bytes(raw)
		rc, out, err = run_main([str(merged), '--no-cache', '--dry-run', '--out', str(self.out)])
		self.assertEqual(rc, 0, err)
		self.assertEqual((self.out / 'rfoundry_dm32_codec.bin').read_bytes(), raw)
		self.assertIn('codec slot already merged in', out)


class UpdateMode(Fixture):
	"""The whole factory update mode flash against serial_loader's simulated loader."""

	def flash(self, fake, *extra):
		return run_main([str(self.image), '--stock', str(self.stock_path), '--port', '/dev/fake-cable', '--yes',
		                 '--no-verify', '--wait', '2', '--out', str(self.out), *extra], opener=lambda dev: fake)

	def test_flashes_the_merged_image_block_for_block(self):
		fake = T.loader.FakeBootloader(model=T.loader.MODELS['dm32'], corrupt={7})
		rc, out, err = self.flash(fake)
		self.assertEqual(rc, 0, err + out)
		raw, _, _ = self.expected()
		self.assertFalse(fake.errors)
		self.assertTrue(fake.done)
		self.assertEqual(fake.image(), raw)
		self.assertEqual(fake.header, ('rfoundry_dm32_codec.bin', len(raw)))
		self.assertEqual(fake.naks, 1)		# a damaged block is sent again
		self.assertIn('hold PTT and SK1', out.replace('Hold', 'hold'))
		self.assertIn('green LED', out)

	def test_waits_for_the_radio_to_enter_update_mode(self):
		loader = T.loader

		class WakesUp(loader.FakeBootloader):
			quiet = 5

			def write(self, b):
				if self.quiet > 0:
					self.quiet -= 1
					return
				super().write(b)
		fake = WakesUp(model=loader.MODELS['dm32'])
		rc, out, err = self.flash(fake)
		self.assertEqual(rc, 0, err)
		self.assertEqual(fake.image(), self.expected()[0])

	def test_another_radio_stops_before_the_erase(self):
		fake = T.loader.FakeBootloader(model=T.loader.MODELS['dm1801pro'])
		rc, out, err = self.flash(fake)
		self.assertEqual(rc, 1)
		self.assertIn('step 3', err)
		self.assertIsNone(fake.header)
		self.assertFalse(fake.blocks)

	def test_silent_radio_gives_up_without_writing(self):
		fake = T.loader.FakeBootloader(model=T.loader.MODELS['dm32'], silent=True)
		rc, out, err = self.flash(fake)
		self.assertEqual(rc, 1)
		self.assertIn('step 1', err)

	def test_declined_confirmation_sends_nothing(self):
		fake = T.loader.FakeBootloader(model=T.loader.MODELS['dm32'])
		with mock.patch.object(fd, 'ask', return_value=False):
			rc, out, err = run_main([str(self.image), '--stock', str(self.stock_path), '--port', '/dev/fake-cable',
			                         '--out', str(self.out)], opener=lambda dev: fake)
		self.assertEqual(rc, 1)
		self.assertEqual(fake.state, 1)
		self.assertFalse(fake.inbuf)


class StubEntry(Fixture):
	"""--rfoundry-enter: the entry over the debug link against stubtool's simulated RadioFoundry, the write against its
	simulated stub radio."""

	def test_dm32_span_takes_the_universal_stub(self):
		st = T.sf.tool('stubtool')

		class DM32(st.FakeRFoundry):
			def write(self, b):
				if b[2] == 0x02:		# VERSION
					rep = bytes([0x82, b[3]]) + (15).to_bytes(2, 'little') + b'\0board=DM-32UV\n'
					self.out = b'\xA5\x5A' + rep + st.crc16_ccitt(rep).to_bytes(2, 'little')
					return
				super().write(b)
		rf = DM32((0x17000, 0x18000))
		radio = st.Radio(rf, log=lambda *a: None)
		radio.attach = lambda: None
		radio.configure = lambda board=None: None
		radio.rfoundry_enter()
		univ = st.stub_univ_image()
		self.assertTrue(rf.entered)
		self.assertEqual(bytes(rf.mem[:len(univ)]), univ)

	def radio(self):
		st = T.sf.tool('stubtool')
		prog = bytearray(b'\xFF' * 0x100000)
		prog[:0x1000] = b'\xB0' * 0x1000				# the bootloader
		prog[FLASH_OFF:FLASH_OFF + 0x5000] = b'\x11' * 0x5000		# the running RadioFoundry
		old = struct.pack('<I', T.sf.SLOT_MAGIC) + b'\x22' * 0x3000	# the codec slot the radio has
		prog[FLASH_OFF + SLOT_OFF:FLASH_OFF + SLOT_OFF + len(old)] = old
		stub = bytes(range(256)) * 7
		fake = st.FakeRadio({'progmem': bytes(prog), 'q128': b'\xFF' * 0x1000000}, stub_len=len(stub))
		enter = lambda radio, image=None: radio.start(wait=2, stub=stub)	# noqa: E731
		return st, fake, old, enter

	def run_stub(self, argv, codec='dm32-048'):
		st, fake, old, enter = self.radio()
		probe = {'port': '/dev/fake-cable', 'board': 'DM-32UV', 'git': 'a7528342', 'codec': codec}
		with mock.patch.object(st.Radio, 'rfoundry_enter', enter), mock.patch.object(st.Radio, 'reset_chip', lambda r: None), \
				mock.patch.object(T.sf, 'probe', lambda dev, log=None: probe), \
				mock.patch.object(T.sf, 'stub_offered', lambda dev, opener=None: True):
			rc, out, err = run_main([str(self.image), '--rfoundry-enter', '--port', '/dev/fake-cable', '--yes', '--no-verify',
			                         '--out', str(self.out), *argv], opener=lambda dev: fake)
		return rc, out, err, fake.images['progmem'], old

	def test_keeps_the_radios_codec_without_a_stock_file(self):
		rc, out, err, prog, old = self.run_stub(['--no-cache'])
		self.assertEqual(rc, 0, err + out)
		self.assertEqual(prog[FLASH_OFF:FLASH_OFF + len(self.app)], self.app)
		self.assertEqual(prog[FLASH_OFF + SLOT_OFF:][:len(old)], old)
		self.assertEqual(prog[:0x1000], b'\xB0' * 0x1000)
		self.assertIn('KEEP', out)

	def test_writes_the_codec_slot_with_a_stock_file(self):
		rc, out, err, prog, old = self.run_stub(['--stock', str(self.stock_path)])
		self.assertEqual(rc, 0, err + out)
		raw, slot, _ = self.expected()
		self.assertEqual(prog[FLASH_OFF:FLASH_OFF + len(raw)], raw)
		self.assertEqual(prog[:0x1000], b'\xB0' * 0x1000)

	def test_no_codec_on_the_radio_and_no_stock_is_refused(self):
		rc, out, err, prog, old = self.run_stub(['--no-cache'], codec='dm32-unknown')
		self.assertEqual(rc, 1)
		self.assertIn('--stock', err)
		self.assertEqual(prog[FLASH_OFF:FLASH_OFF + 0x5000], b'\x11' * 0x5000)


@unittest.skipUnless(STOCK.is_file(), 'the 048 stock file is not here (DM32_STOCK)')
class RealStockFile(unittest.TestCase):
	"""The merge from Baofeng's own 048 file equals the web flasher's, byte for byte (hashes above)."""

	def test_slot_matches_the_web_flasher(self):
		data, name, prof = fd.load_stock(T, STOCK, remember=False)
		self.assertEqual(prof['name'], 'DM32.01.L01.048.bin')
		slot, info = fd.build_slot(T, b'\x01' * 100, data)
		self.assertEqual(hashlib.sha256(slot).hexdigest(), WEB_SLOT_SHA256)
		self.assertEqual(info['code_sha256'], prof['code_sha256'])

	@unittest.skipUnless(RELEASE.is_file(), 'the v2026.11.28 release image is not here')
	def test_release_image_sends_what_the_web_flasher_sends(self):
		data, _, prof = fd.load_stock(T, STOCK, remember=False)
		image = fd.Image(T, RELEASE)
		slot, info = fd.build_slot(T, image.app, data)
		raw, plan = fd.make_plan(T, image, slot, info, str(STOCK), prof, T.sf.BOOTLOADER, None, 'merge')
		self.assertEqual(hashlib.sha256(raw).hexdigest(), WEB_RELEASE_SENT_SHA256)


if __name__ == '__main__':
	unittest.main()
