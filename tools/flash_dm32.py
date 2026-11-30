#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Flash your own DM-32UV build (or a release image) from the terminal, with the AMBE codec merged in from Baofeng's
stock firmware file.

    python3 tools/flash_dm32.py --stock DM32_L01_048_20250821.bin --dry-run   merged image + plan, touches nothing
    python3 tools/flash_dm32.py                          the default build, codec from the cached stock file
    python3 tools/flash_dm32.py --variant multimode      build/current/build/dm32-multimode/rfoundry_dm32.bin
    python3 tools/flash_dm32.py path/to/image.bin        any codec-less image (a release .bin with its .json next to it)
    python3 tools/flash_dm32.py --probe                  update mode identification only (steps 1-3, writes nothing)
    python3 tools/flash_dm32.py --status                 ask a running RadioFoundry what it is (read only)
    python3 tools/flash_dm32.py --rfoundry-enter         radio already on RadioFoundry: flash over its debug link

This is a thin wrapper around RadioFoundry's own tools at the commit tools/build_current.py builds on (rfoundry's
serialflash.py, tools/hrc7000_codec.py, tools/serial_loader.py, stub/stubtool.py): it does not speak any protocol
itself. They are taken from the build tree (build/current) or, without one, from a clone of that commit in
build/radiofoundry-tools.

Routes:
  bootloader (default)  Baofeng's factory update mode: radio off, hold PTT and SK1, switch on, green LED. The loader
                        erases the whole application area 0x0300C000..0x030FFFFF, codec slot included, so the codec
                        is always merged in from the stock file.
  --rfoundry-enter      the radio runs a RadioFoundry build with CONFIG_STUB_ENTRY=y and answers on the cable: the
                        firmware loads the RAM stub over its debug link, the stub rewrites only the 4 KB sectors that
                        differ (checked by CRC) and restarts the radio. No keys to hold; the codec slot is kept when
                        no stock file is given.

The codec is DVSI's and Baofeng's: it is never stored in this repository. The merged images are written under build/
(ignored by git); the stock file is remembered in ~/.cache/dm32-nxdn-p25/stock/ for later runs.
"""
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BOARD = 'dm32'
VARIANTS = ('full', 'multimode', 'dmr-fm')
TOOLS_DIR = ROOT / 'build/radiofoundry-tools'
OUT_DIR = ROOT / 'build/flash'
CACHE = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'dm32-nxdn-p25/stock'
STOCK_MAGIC = b'BFUV32-V2'
MARKS = (b'RadioFoundry', b'OpenDigitalRadio')	# what the web flasher recognizes a RadioFoundry image by


class FlashError(Exception):
	pass


def say(msg=''):
	print(msg, flush=True)


def sha256(data):
	return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------------------------------------------
# RadioFoundry's tools, at the pinned commit

def pinned():
	"""(commit, upstream URL) that tools/build_current.py builds on."""
	spec = importlib.util.spec_from_file_location('dm32_build_current', ROOT / 'tools/build_current.py')
	mod = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(mod)
	return mod.PIN, mod.UPSTREAM


def git_head(tree):
	try:
		return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=tree, text=True, stderr=subprocess.DEVNULL).strip()
	except (OSError, subprocess.CalledProcessError):
		return None


def has_tools(tree):
	return all((tree / p).is_file() for p in ('tools/rfoundry/rfoundry/serialflash.py', 'tools/serial_loader.py',
	                                          'tools/hrc7000_codec.py', 'stub/stubtool.py'))


def find_tools(explicit=None, fetch=True, log=say):
	"""The RadioFoundry checkout whose flashing tools are used: --rf-tree, else build/current at the pin (the build
	tree: what tools/build_current.py built from), else build/radiofoundry-tools (cloned at the pin when missing)."""
	pin, upstream = pinned()
	if explicit:
		tree = Path(explicit).resolve()
		if not has_tools(tree):
			raise FlashError('%s is not a RadioFoundry checkout (no tools/rfoundry, serial_loader.py, stub/stubtool.py)' % tree)
		head = git_head(tree)
		if head and head != pin:
			log('note     %s is at %s, not at the pinned %s' % (tree, head[:12], pin[:12]))
		return tree
	for tree in (ROOT / 'build/current', TOOLS_DIR):
		if has_tools(tree) and git_head(tree) == pin:
			return tree
	if (TOOLS_DIR / '.git').exists():
		raise FlashError('%s is not at the pinned RadioFoundry commit %s: remove it and run again' % (TOOLS_DIR, pin))
	if not fetch:
		raise FlashError('no RadioFoundry tools: run tools/build_current.py, or this tool once with network access')
	log('fetch    RadioFoundry %s (the commit tools/build_current.py builds on) into %s' % (pin[:12], TOOLS_DIR))
	TOOLS_DIR.mkdir(parents=True, exist_ok=True)
	for cmd in (['git', 'init', '-q', '.'], ['git', 'config', 'core.autocrlf', 'false'],
	            ['git', 'remote', 'add', 'origin', upstream], ['git', 'fetch', '-q', '--depth=1', 'origin', pin],
	            ['git', 'checkout', '-q', '--detach', pin]):
		subprocess.run(cmd, cwd=TOOLS_DIR, check=True)
	if git_head(TOOLS_DIR) != pin or not has_tools(TOOLS_DIR):
		raise FlashError('the clone in %s is not the pinned commit' % TOOLS_DIR)
	return TOOLS_DIR


class Tools:
	"""rfoundry's boards, manifest and serialflash, and the tool scripts serialflash wraps, all from one checkout."""

	def __init__(self, tree):
		self.tree = Path(tree)
		pkg = str(self.tree / 'tools/rfoundry')
		if pkg not in sys.path:
			sys.path.insert(0, pkg)
		from rfoundry import boards, debuglink, manifest, serialflash
		if Path(serialflash.__file__).resolve().parents[3] != self.tree.resolve():
			raise FlashError('rfoundry was already imported from %s' % serialflash.__file__)
		self.boards, self.debuglink, self.mf, self.sf = boards, debuglink, manifest, serialflash
		self.board = boards.get(BOARD)
		self.loader = serialflash.tool('serial_loader')
		self.codec = serialflash.tool('hrc7000_codec')
		self.model = self.loader.MODELS[BOARD]


# ---------------------------------------------------------------------------------------------------------------
# the image

def default_image(variant=None, tree=None):
	"""tools/build_current.py's output: build/current/build/dm32[-VARIANT]/rfoundry_dm32.bin."""
	base = Path(tree or ROOT / 'build/current') / 'build'
	if variant:
		return base / (BOARD if variant == 'full' else '%s-%s' % (BOARD, variant)) / ('rfoundry_%s.bin' % BOARD)
	full = base / BOARD / ('rfoundry_%s.bin' % BOARD)
	if full.is_file():
		return full
	found = sorted(base.glob('%s*/rfoundry_%s.bin' % (BOARD, BOARD)), key=lambda p: p.stat().st_mtime, reverse=True)
	if found:
		return found[0]
	raise FlashError('no build found under %s: run python3 tools/build_current.py first, or name an image' % base)


class Image:
	"""A codec-less application image linked at 0x0300C000 (or a merged _codec.bin), checked."""

	def __init__(self, tools, path, manifest_path=None):
		t = tools
		self.path = Path(path)
		data = self.path.read_bytes()
		if data.startswith(STOCK_MAGIC):
			raise FlashError('%s is a Baofeng firmware file, not a RadioFoundry image: give it with --stock' % path)
		if data.startswith(b'\x7fELF'):
			raise FlashError('%s is an ELF file: use the .bin next to it' % path)
		self.app, self.slot = t.sf.split_slot(t.board, data)
		if self.slot is not None:
			info = t.codec.parse_slot(self.slot)
			if info is None:
				raise FlashError('%s carries a damaged codec slot (header or CRC wrong)' % path)
			self.slot = self.slot[:info['length']]
		man = Path(manifest_path) if manifest_path else self.path.with_suffix('.json')
		self.manifest_path = man if man.is_file() and self.slot is None else None
		try:
			if self.manifest_path:
				self.manifest = t.mf.load(str(man))
			else:
				self.manifest = t.mf.for_dev_build(t.board, self.app)
			t.mf.verify(self.manifest, self.app, BOARD)
		except t.mf.ManifestError as e:
			raise FlashError('%s: %s' % (path, e))
		try:
			t.loader.check_image(self.app, t.model)
		except t.loader.FlashError as e:
			raise FlashError('%s: %s' % (path, e))
		if not any(m in self.app for m in MARKS):
			raise FlashError('%s does not look like a RadioFoundry build (no "RadioFoundry" string in it)' % path)

	@property
	def kind(self):
		if self.manifest_path:
			return 'release %s (git %s), SHA-256 verified against %s' % (
				self.manifest.get('version'), self.manifest.get('git'), self.manifest_path.name)
		return 'local build (no manifest)' + (', codec slot already merged in' if self.slot else '')


# ---------------------------------------------------------------------------------------------------------------
# the codec source: the stock firmware file (or the ZIP Baofeng ships it in), remembered for later runs

def stock_candidates(data, name):
	"""(name, bytes) of a file, or of each member of a ZIP."""
	if data[:4] == b'PK\x03\x04':
		with zipfile.ZipFile(io.BytesIO(data)) as z:
			return [(name + ':' + i.filename, z.read(i)) for i in z.infolist() if not i.is_dir() and i.file_size < 4 << 20]
	return [(name, data)]


def load_stock(tools, path=None, cache=None, remember=True, log=say):
	"""(stock bytes, where from, profile) of a supported DM-32UV stock firmware file: --stock FILE (or a ZIP holding
	it), else the newest one in the cache. None when there is none."""
	dc = tools.codec
	cache = Path(cache) if cache else CACHE
	if path:
		path = Path(path).expanduser()
		got = []
		for name, data in stock_candidates(path.read_bytes(), str(path)):
			prof = dc.identify(data, board=BOARD)
			if prof is not None:
				got.append((name, data, prof))
		if not got:
			supported = ', '.join('%s (%s...)' % (p['name'], h[:8]) for h, p in dc.PROFILES.items()
			                      if p['board'] == BOARD and p.get('kind') != 'progmem')
			raise FlashError('%s is not a DM-32UV stock firmware file this tool can take the codec from (sha256 %s). '
			                 'Supported: %s' % (path, sha256(path.read_bytes()), supported))
		name, data, prof = got[0]
		if remember:
			cache.mkdir(parents=True, exist_ok=True)
			keep = cache / ('%s-%s' % (sha256(data)[:16], prof['name'].replace(' ', '_')))
			if not keep.is_file():
				keep.write_bytes(data)
				log('cache    stock file remembered as %s (later runs need no --stock)' % keep)
		return data, name, prof
	if cache.is_dir():
		for keep in sorted(cache.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
			data = keep.read_bytes()
			prof = dc.identify(data, board=BOARD)
			if prof is not None:
				return data, str(keep), prof
	return None


def build_slot(tools, app, stock):
	"""The codec slot from the stock file (tools/hrc7000_codec.py through serialflash, checked by SHA-256 and parsed
	back): (slot bytes, parsed header)."""
	try:
		slot, _ = tools.sf.slot_from_file(tools.board, app, stock)
	except tools.sf.SerialError as e:
		raise FlashError(str(e))
	info = tools.codec.parse_slot(slot)
	if info is None:
		raise FlashError('the codec slot built from the stock file does not check out (header or CRC)')
	return slot, info


# ---------------------------------------------------------------------------------------------------------------
# the plan

def check_output_dir(out):
	out = Path(out).resolve()
	if (out == ROOT or ROOT in out.parents) and not (out == ROOT / 'build' or (ROOT / 'build') in out.parents):
		raise FlashError('the merged image holds the proprietary codec: write it under build/ (ignored by git), not %s'
		                 % out)
	return out


def make_plan(tools, image, slot, slot_info, stock_name, stock_prof, route, out_dir, codec_mode):
	"""What will be written, with every hash, and the files: <stem>_codec.bin (raw, what the cable sends) and
	<stem>_codec_BFUV32.bin (the same as a Baofeng firmware file, for the vendor's updater or the web flasher)."""
	t = tools
	raw = t.sf.contiguous(t.board, image.app, slot if codec_mode == 'merge' else None)
	if raw[:len(image.app)] != image.app:
		raise FlashError('internal: the merged image does not start with the application')
	try:
		t.loader.check_image(raw, t.model)
	except t.loader.FlashError as e:
		raise FlashError(str(e))
	plan = {
		'board': t.board.name, 'route': route, 'codec_mode': codec_mode,
		'rf_tools': str(t.tree), 'rf_tools_commit': git_head(t.tree),
		'image': {'path': str(image.path), 'size': len(image.app), 'sha256': sha256(image.app),
		          'range': [t.board.app_base, t.board.app_base + len(image.app)], 'kind': image.kind,
		          'version': image.manifest.get('version'), 'git': image.manifest.get('git')},
		'write': {'size': len(raw), 'sha256': sha256(raw), 'range': [t.board.app_base, t.board.app_base + len(raw)],
		          'blocks': t.loader.blocks_needed(len(raw))},
		'protected': [list(r) for r in t.board.protected],
	}
	if codec_mode == 'merge':
		at = t.board.codec.windows[0][0]
		plan['codec'] = {'source': stock_name, 'profile': stock_prof['name'] if stock_prof else 'from the image',
		                 'tag': slot_info['tag'], 'code_sha256': slot_info['code_sha256'],
		                 'tables_sha256': slot_info['tables_sha256'], 'slot_range': [at, at + len(slot)],
		                 'slot_size': len(slot), 'slot_sha256': sha256(slot), 'relocations': len(slot_info['relocations'])}
		if stock_prof and slot_info['code_sha256'] != stock_prof['code_sha256']:
			raise FlashError('internal: the slot\'s code is not the stock file\'s codec')
	if out_dir:
		out = check_output_dir(out_dir)
		out.mkdir(parents=True, exist_ok=True)
		stem = image.path.stem[:-len('_codec')] if image.path.stem.endswith('_codec') else image.path.stem
		suffix = '_codec' if codec_mode == 'merge' else '_app'
		raw_path, wrapped_path = out / (stem + suffix + '.bin'), out / (stem + suffix + '_BFUV32.bin')
		wrapped = t.loader.wrap(raw, t.model)
		if t.loader.unwrap(wrapped, t.model) != (raw, 'vendor'):
			raise FlashError('internal: the BFUV32 wrapper does not round trip')
		raw_path.write_bytes(raw)
		wrapped_path.write_bytes(wrapped)
		plan['files'] = {'raw': str(raw_path), 'wrapped': str(wrapped_path), 'wrapped_sha256': sha256(wrapped)}
		(out / (stem + suffix + '.plan.json')).write_text(json.dumps(plan, indent=2) + '\n')
		plan['files']['plan'] = str(out / (stem + suffix + '.plan.json'))
	return raw, plan


def show_plan(tools, plan, describe_route):
	t = tools
	h = lambda a: '0x%08X' % a	# noqa: E731
	im, wr = plan['image'], plan['write']
	say('')
	say('DM-32UV flash plan')
	say('  RF tools  %s (commit %s)' % (plan['rf_tools'], (plan['rf_tools_commit'] or 'unknown')[:12]))
	say('  image     %s' % im['path'])
	say('            %s' % im['kind'])
	say('            %d bytes, %s..%s, sha256 %s' % (im['size'], h(im['range'][0]), h(im['range'][1] - 1), im['sha256']))
	if 'codec' in plan:
		c = plan['codec']
		say('  codec     %s from %s' % (c['profile'], c['source']))
		say('            code sha256 %s, tables sha256 %s' % (c['code_sha256'], c['tables_sha256']))
		say('            slot %s..%s, %d bytes, stock tag %03d, %d relocations, sha256 %s'
		    % (h(c['slot_range'][0]), h(c['slot_range'][1] - 1), c['slot_size'], c['tag'], c['relocations'], c['slot_sha256']))
	else:
		say('  codec     kept: the codec slot %s..%s is not written' % (h(t.board.codec.windows[0][0]), h(t.board.flash_end - 1)))
	say('  write     %s..%s, %d bytes in %d blocks of 1 KB, sha256 %s'
	    % (h(wr['range'][0]), h(wr['range'][1] - 1), wr['size'], wr['blocks'], wr['sha256']))
	for key, label in (('raw', 'raw image'), ('wrapped', 'BFUV32'), ('plan', 'plan')):
		if key in plan.get('files', {}):
			say('  %-9s %s' % (label, plan['files'][key]))
	say('  route     %s' % describe_route)
	for line in t.sf.describe(t.board, plan['route'], b'\0' * wr['size'], plan['codec_mode']):
		say('            ' + line)
	say('')


# ---------------------------------------------------------------------------------------------------------------
# the radio

def find_port(tools, port):
	try:
		return tools.sf.find_cable(port)
	except tools.sf.SerialError as e:
		raise FlashError(str(e))


def ask(prompt, yes=False):
	if yes:
		return True
	if not sys.stdin.isatty():
		raise FlashError('this needs you at the radio: run it in a terminal (or pass --yes)')
	try:
		return input(prompt).strip().lower() in ('y', 'yes')
	except EOFError:
		return False


def update_mode_steps(tools):
	m = tools.model
	return ['  1. Switch the radio OFF. Keep the programming cable plugged into the radio and the computer.',
	        '  2. Hold %s and switch the radio ON while holding them.' % m.keys,
	        '  3. %s and the screen stays dark: that is update mode. Release the keys.' % (m.sign or 'The radio shows no normal start-up'),
	        '  (The loader answers once per power-on: if anything else talked to it, switch off and do 1-3 again.)']


def flash_bootloader(tools, dev, raw, name, yes=False, wait=120, opener=None, progress=None):
	say('Put the radio in update mode now:')
	for line in update_mode_steps(tools):
		say(line)
	if not yes:
		if not sys.stdin.isatty():
			raise FlashError('update mode needs you at the radio: run in a terminal, or pass --yes')
		try:
			input('Press Enter when the green LED is on (Ctrl-C stops; nothing has been written yet) ')
		except EOFError:
			raise FlashError('stopped: nothing was written')
	say('waiting  for the update mode loader on %s (up to %d s) ...' % (dev, wait))
	try:
		tools.sf.flash_bootloader(dev, raw, tools.board, log=say, progress=progress or bar('blocks'), wait_s=wait,
		                          opener=opener, name=name)
	except tools.sf.SerialError as e:
		raise FlashError('%s. If the erase had started, the radio stays in update mode at every power-on with the '
		                 'keys held: run the same command again' % e)


def flash_stub(tools, dev, raw, opener=None, progress=None):
	try:
		return tools.sf.flash_stub(dev, raw, log=lambda m: say('         ' + m), progress=progress or bar('sectors'),
		                           opener=opener)
	except tools.sf.SerialError as e:
		raise FlashError(str(e))


def bar(what):
	def progress(done, total):
		sys.stdout.write('\r         %d/%d %s (%d%%)' % (done, total, what, done * 100 // max(total, 1)))
		sys.stdout.flush()
		if done >= total:
			sys.stdout.write('\n')
	return progress


def probe_running(tools, dev, opener=None):
	"""Read only: RadioFoundry's VERSION over the debug link and whether it offers stub entry. (probe or None, offered)"""
	p = tools.sf.probe(dev)
	if not p:
		return None, False
	pb = tools.boards.from_debuglink_name(p.get('board') or '')
	if pb is None or pb.id != BOARD:
		raise FlashError('the radio on %s reports board %r, not a DM-32UV: refusing' % (dev, p.get('board')))
	return p, tools.sf.stub_offered(dev, opener=opener)


def verify_after(tools, dev, image, expect_codec, wait=25):
	say('checking the radio after its restart (up to %d s; --no-verify skips this) ...' % wait)
	p = tools.sf.wait_for_rfoundry(dev, wait)
	if p is None:
		say('the radio did not answer on its debug link. If the screen shows RadioFoundry, all is well.')
		return 0
	want = image.manifest.get('git')
	say('radio    RadioFoundry git %s, codec %s' % (p.get('git'), p.get('codec')))
	if want and want != 'unknown' and not (p.get('git') or '').startswith(want):
		say('WARNING  the radio reports git %s, the image is %s' % (p.get('git'), want))
		return 1
	if tools.board.codec_present(p.get('codec')):
		say('ok       DMR voice is ready')
		return 0
	say('note     the radio reports no usable codec (%s): FM works, DMR voice is off' % p.get('codec'))
	return 1 if expect_codec else 0


# ---------------------------------------------------------------------------------------------------------------

def main(argv=None, opener=None):
	ap = argparse.ArgumentParser(description=__doc__.split('\n')[0], epilog=__doc__.split('\n\n', 1)[1],
	                             formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument('image', nargs='?', help='image to flash (default: the build of tools/build_current.py)')
	ap.add_argument('--variant', choices=VARIANTS, help='pick build/current/build/dm32[-VARIANT]/rfoundry_dm32.bin')
	ap.add_argument('--tree', help='the build tree of tools/build_current.py --tree (default build/current)')
	ap.add_argument('--manifest', help='the image\'s manifest (default: IMAGE with .json, when present)')
	ap.add_argument('--stock', metavar='FILE', help='Baofeng stock firmware file (or its ZIP) to take the codec from; '
	                'remembered for later runs')
	ap.add_argument('--no-cache', action='store_true', help='neither read nor remember the stock file in the cache')
	ap.add_argument('--port', help='the programming cable (default: the only CH340/FTDI/CP210x/PL2303 cable)')
	ap.add_argument('--rf-tree', help='RadioFoundry checkout whose tools are used (default: build/current, else '
	                'build/radiofoundry-tools at the pinned commit)')
	ap.add_argument('--out', default=str(OUT_DIR), help='where the merged and wrapped images go (default build/flash)')
	ap.add_argument('--dry-run', action='store_true', help='check, merge, write the files and print the plan; '
	                'no serial port is opened')
	ap.add_argument('--probe', action='store_true', help='identify the update mode loader (steps 1-3), write nothing')
	ap.add_argument('--status', action='store_true', help='ask a running RadioFoundry for VERSION and stub entry '
	                '(read only): whether --rfoundry-enter can work')
	ap.add_argument('--rfoundry-enter', action='store_true', help='flash through a running RadioFoundry\'s stub entry '
	                'instead of the update mode')
	ap.add_argument('--allow-no-codec', action='store_true', help='--rfoundry-enter without a stock file on a radio '
	                'that reports no codec (FM only until the next flash with --stock)')
	ap.add_argument('--wait', type=int, default=120, help='seconds to wait for the update mode loader (default 120)')
	ap.add_argument('--yes', '-y', action='store_true', help='no questions (for scripts; update mode still has to '
	                'be entered by hand)')
	ap.add_argument('--no-verify', action='store_true', help='don\'t ask the radio what it runs after the restart')
	ap.add_argument('--list-ports', action='store_true', help='list the USB-serial cables found (nothing is opened)')
	a = ap.parse_args(argv)
	try:
		tools = Tools(find_tools(a.rf_tree))
		if a.list_ports:
			for dev, desc in tools.loader.list_cables():
				say('%s  %s' % (dev, desc))
			return 0
		if a.probe:
			dev = find_port(tools, a.port)
			say('probe    %s: the radio must be in update mode already:' % dev)
			for line in update_mode_steps(tools):
				say(line)
			if not a.yes and sys.stdin.isatty():
				input('Press Enter when the green LED is on (only steps 1-3 are sent; nothing is written) ')
			try:
				return tools.loader.probe(dev)
			except tools.loader.FlashError as e:
				raise FlashError(str(e))
		if a.status:
			dev = find_port(tools, a.port)
			p, offered = probe_running(tools, dev, opener)
			if not p:
				say('no RadioFoundry answers on %s (switched on normally? cable in?)' % dev)
				return 1
			say('radio    %s on %s: git %s, codec %s (%s), stub entry %s' % (
				p.get('board'), dev, p.get('git'), p.get('codec'),
				'usable' if tools.board.codec_present(p.get('codec')) else 'NOT usable', 'offered' if offered else 'not offered'))
			say('         --rfoundry-enter %s' % ('can be used' if offered else 'is not available: use the update mode'))
			return 0

		path = Path(a.image) if a.image else default_image(a.variant, a.tree)
		if not path.is_file():
			raise FlashError('%s: no such image (build it with tools/build_current.py%s)'
			                 % (path, ' --variant ' + a.variant if a.variant else ''))
		image = Image(tools, path, a.manifest)
		say('image    %s: %s' % (path, image.kind))

		stock = None
		if a.stock or not a.no_cache:
			stock = load_stock(tools, a.stock, remember=not a.no_cache)
		route = tools.sf.STUB if a.rfoundry_enter else tools.sf.BOOTLOADER
		dev = probe = None
		if not a.dry_run:
			dev = find_port(tools, a.port)
			say('cable    %s' % dev)
		if route == tools.sf.STUB and not a.dry_run:
			probe, offered = probe_running(tools, dev, opener)
			if not probe:
				raise FlashError('no RadioFoundry answers on %s: switch the radio on normally, or flash through update '
				                 'mode (leave out --rfoundry-enter)' % dev)
			if not offered:
				raise FlashError('RadioFoundry on the radio does not offer stub entry (built without CONFIG_STUB_ENTRY=y): '
				                 'leave out --rfoundry-enter')
			say('radio    RadioFoundry git %s, codec %s, stub entry offered' % (probe.get('git'), probe.get('codec')))
		try:
			mode, why, risk, expect_codec, source = tools.sf.decide_codec(
				tools.board, route, 'auto', image.slot is not None, stock is not None,
				probe if not a.dry_run else {'codec': tools.board.codec.id})
		except tools.sf.SerialError as e:
			raise FlashError('%s.\nGive the stock file once with --stock %s' % (e, '<path>/DM32_L01_048_20250821.bin'))
		if risk and not a.allow_no_codec:
			raise FlashError(risk + ': give --stock FILE (or --allow-no-codec)')
		slot, slot_info, stock_name, stock_prof = None, None, None, None
		if mode == 'merge':
			if source == 'image':
				slot, slot_info, stock_name = image.slot, tools.codec.parse_slot(image.slot), str(path)
			else:
				data, stock_name, stock_prof = stock
				slot, slot_info = build_slot(tools, image.app, data)
		say('codec    %s: %s' % (mode.upper(), why))
		raw, plan = make_plan(tools, image, slot, slot_info, stock_name, stock_prof, route, a.out, mode)
		describe = ('Baofeng factory update mode (%s at power-on), 115200 8N1' % tools.model.keys if route == tools.sf.BOOTLOADER
		            else 'RadioFoundry stub entry over the debug link (--rfoundry-enter), 115200 8N1')
		show_plan(tools, plan, describe + (' on %s' % dev if dev else ''))
		if a.dry_run:
			say('dry run: nothing was sent to any radio, no serial port was opened')
			return 0

		if not ask('Flash this to the DM-32UV on %s? [y/N] ' % dev, a.yes):
			say('nothing done')
			return 1
		name = Path(plan['files']['raw']).name if 'files' in plan else path.name
		if route == tools.sf.BOOTLOADER:
			flash_bootloader(tools, dev, raw, name, a.yes, a.wait, opener)
			say('done     written; the radio restarts into the new firmware')
		else:
			written, same = flash_stub(tools, dev, raw, opener)
			say('done     %d sector(s) written, %d unchanged, every one checked by CRC; the radio restarts' % (written, same))
		if a.no_verify:
			return 0
		return verify_after(tools, dev, image, expect_codec)
	except FlashError as e:
		print('flash_dm32: %s' % e, file=sys.stderr)
		return 1
	except KeyboardInterrupt:
		print('\nflash_dm32: stopped', file=sys.stderr)
		return 1


if __name__ == '__main__':
	sys.exit(main())
