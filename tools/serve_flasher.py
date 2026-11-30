#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Serve the DM-32UV web flasher on http://localhost with your own builds in its firmware list.

    python3 tools/serve_flasher.py                 http://localhost:8032/flash/ (Spanish) and /en/flash/ (English)
    python3 tools/serve_flasher.py --port 9000
    python3 tools/serve_flasher.py --image path/to/rfoundry_dm32.bin --variant full
    python3 tools/serve_flasher.py --hosted-only   the flasher as published, no local builds

The flasher (https://github.com/donttellmeimcute/dm32-web-cps-flasher, MIT, RadioFoundry's web flasher adapted by
lyra XE1POC) is cloned at a pinned commit into build/web-flasher (ignored by git; nothing of it is copied into this
repository) and served unchanged, from 127.0.0.1 only. Web Serial needs a secure context, and http://localhost is one.

Only data/releases.json is answered differently: every build of tools/build_current.py found in
build/current/build/dm32*/rfoundry_dm32.bin takes the place of the published image of its preset (dm32 -> Completa /
Full, dm32-multimode -> Multimodo, dm32-dmr-fm -> DMR + FM), with a manifest made by RadioFoundry's own manifest.py
and served from /local-builds/. A new build is picked up on the next page load; no restart needed. The codec is merged
in the browser from the stock firmware file you pick there, as on the published site.
"""
import argparse
import functools
import hashlib
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
FLASHER_URL = 'https://github.com/donttellmeimcute/dm32-web-cps-flasher.git'
FLASHER_PIN = '83c99db4eeb374125a9348574a91b9328a852a00'	# 2026-11-28, release 2026.11.28-a7528342
FLASHER_DIR = ROOT / 'build/web-flasher'
VARIANT_DIRS = {'dm32': 'full', 'dm32-multimode': 'multimode', 'dm32-dmr-fm': 'dmr-fm'}

spec = importlib.util.spec_from_file_location('flash_dm32', ROOT / 'tools/flash_dm32.py')
fd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fd)


def ensure_flasher(where=FLASHER_DIR, pin=FLASHER_PIN, log=print):
	if (where / '.git').exists():
		if fd.git_head(where) != pin:
			raise fd.FlashError('%s is not at the pinned flasher commit %s: remove it and run again' % (where, pin))
		return where
	log('fetch    the web flasher %s at %s into %s' % (FLASHER_URL, pin[:12], where))
	where.mkdir(parents=True, exist_ok=True)
	for cmd in (['git', 'init', '-q', '.'], ['git', 'remote', 'add', 'origin', FLASHER_URL],
	            ['git', 'fetch', '-q', '--depth=1', 'origin', pin], ['git', 'checkout', '-q', '--detach', pin]):
		subprocess.run(cmd, cwd=where, check=True)
	if fd.git_head(where) != pin:
		raise fd.FlashError('the clone in %s is not the pinned commit' % where)
	return where


def make_print(tree, goal, variant):
	args = ['make', '-s', '-C', str(tree), 'BOARD=dm32', goal] + (['VARIANT=' + variant] if variant != 'full' else [])
	return subprocess.run(args, capture_output=True, text=True, check=True, timeout=60).stdout.split()


def build_features(tree, build_dir, variant):
	"""(features, off) of a build as RadioFoundry's release.py lists them: build_info holds the preset and the switches
	it had off (the Makefile's RFOUNDRY_OFF); the switches on are the rest of the board's FEATURES, without those it
	can't have. ('', '') when the tree can't say."""
	try:
		info = (build_dir / 'build_info').read_text().split()
		off = info[1] if len(info) > 1 else ''
		names = [kv.split('=')[0] for kv in make_print(tree, 'print-config', variant)]
		never = set(make_print(tree, 'print-unsupported', variant)) | set(make_print(tree, 'print-not-written', variant))
	except (OSError, IndexError, subprocess.SubprocessError):
		return '', ''
	gone = set(off.split(',')) | never
	return ','.join(n for n in names if n not in gone), off


class LocalBuilds:
	"""The local images and their manifests, re-read when a file changes."""

	def __init__(self, tools, tree, explicit=()):
		self.tools, self.tree, self.explicit = tools, Path(tree), list(explicit)
		self.cache = {}

	def found(self):
		out = {}
		base = self.tree / 'build'
		for name, variant in VARIANT_DIRS.items():
			p = base / name / 'rfoundry_dm32.bin'
			if p.is_file():
				out[variant] = p
		for p, variant in self.explicit:
			out[variant] = Path(p)
		return out

	def entry(self, variant, path):
		st = path.stat()
		key = (str(path), st.st_mtime_ns, st.st_size)
		if self.cache.get(variant, (None,))[0] == key:
			return self.cache[variant][1]
		t = self.tools
		image = fd.Image(t, path)		# the same checks as the command-line flasher
		if image.slot is not None:
			raise fd.FlashError('%s has the codec merged in: serve the codec-less image' % path)
		data = image.app
		sha = hashlib.sha256(data).hexdigest()
		version = 'local-%s' % sha[:8]
		features, off = build_features(self.tree, path.parent, variant) if not image.manifest_path else (
			image.manifest.get('features', ''), image.manifest.get('off', ''))
		stem = 'rfoundry-dm32%s-%s' % ('' if variant == 'full' else '-' + variant, version)
		man = t.mf.generate(t.board, data, version, '0' * 40, features=features, file_name=stem + '.bin')
		man.update(git='unknown', dev_build=True, variant=variant, off=off, git_time=int(st.st_mtime))
		t.mf.verify(man, data, 'dm32')
		rel = {'board': 'dm32', 'variant': variant, 'version': version, 'name': 'LOCAL BUILD %s (%s)' % (version, path),
		       'git': 'unknown', 'git_time': int(st.st_mtime), 'features': features, 'off': off,
		       'image': 'local-builds/%s.bin' % stem, 'manifest': 'local-builds/%s.json' % stem,
		       'size': len(data), 'sha256': sha}
		files = {stem + '.bin': ('application/octet-stream', data),
		         stem + '.json': ('application/json', (json.dumps(man, indent=2) + '\n').encode())}
		self.cache[variant] = (key, (rel, files))
		return rel, files

	def catalog(self, hosted):
		"""releases.json: the local builds in place of the published images of their presets, the rest as published.
		git_time is now, so the flasher prefers this catalog over the one it also fetches from GitHub."""
		rels, files, notes = [], {}, []
		for variant, path in self.found().items():
			try:
				rel, f = self.entry(variant, path)
			except (OSError, fd.FlashError, self.tools.mf.ManifestError) as e:
				notes.append('%s: %s' % (path, e))
				continue
			rels.append(rel)
			files.update(f)
		local = {r['variant'] for r in rels}
		rels += [r for r in hosted if not (r.get('board') == 'dm32' and (r.get('variant') or 'full') in local)]
		if rels:
			rels[0] = dict(rels[0], git_time=max(int(time.time()), rels[0].get('git_time') or 0))
		return {'releases': rels}, files, notes


def make_handler(root, builds, hosted_only):
	hosted = json.loads((root / 'data/releases.json').read_text())['releases']

	class Handler(SimpleHTTPRequestHandler):
		def end_headers(self):
			self.send_header('Cache-Control', 'no-cache')
			super().end_headers()

		def log_message(self, fmt, *args):
			if '/local-builds/' in self.path or 'releases.json' in self.path:
				sys.stderr.write('serve    %s\n' % (fmt % args))

		def reply(self, ctype, body):
			self.send_response(HTTPStatus.OK)
			self.send_header('Content-Type', ctype)
			self.send_header('Content-Length', str(len(body)))
			self.end_headers()
			if self.command != 'HEAD':
				self.wfile.write(body)

		def local(self):
			path = self.path.split('?', 1)[0]
			if hosted_only:
				return False
			if path == '/data/releases.json':
				cat, _, notes = builds.catalog(hosted)
				for n in notes:
					sys.stderr.write('skipped  %s\n' % n)
				self.reply('application/json', (json.dumps(cat, indent=1) + '\n').encode())
				return True
			if path.startswith('/local-builds/'):
				_, files, _ = builds.catalog(hosted)
				f = files.get(path[len('/local-builds/'):])
				if f is None:
					self.send_error(HTTPStatus.NOT_FOUND)
				else:
					self.reply(*f)
				return True
			return False

		def do_GET(self):
			if not self.local():
				super().do_GET()

		def do_HEAD(self):
			if not self.local():
				super().do_HEAD()

	return functools.partial(Handler, directory=str(root))


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__.split('\n')[0], epilog=__doc__.split('\n\n', 1)[1],
	                             formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument('--port', type=int, default=8032)
	ap.add_argument('--tree', default=str(ROOT / 'build/current'), help='the build tree (default build/current)')
	ap.add_argument('--image', action='append', default=[], help='serve this image (codec-less) too; with --variant')
	ap.add_argument('--variant', choices=fd.VARIANTS, default='full', help='the preset --image stands for')
	ap.add_argument('--flasher-dir', default=str(FLASHER_DIR), help='where the flasher is cloned (default build/web-flasher)')
	ap.add_argument('--rf-tree', help='RadioFoundry checkout for the manifest code (as flash_dm32.py --rf-tree)')
	ap.add_argument('--hosted-only', action='store_true', help='serve the flasher unchanged, without local builds')
	a = ap.parse_args(argv)
	try:
		root = ensure_flasher(Path(a.flasher_dir))
		tools = fd.Tools(fd.find_tools(a.rf_tree))
		builds = LocalBuilds(tools, a.tree, [(p, a.variant) for p in a.image])
	except (fd.FlashError, subprocess.CalledProcessError) as e:
		print('serve_flasher: %s' % e, file=sys.stderr)
		return 1
	if not a.hosted_only:
		cat, _, notes = builds.catalog([])
		for r in cat['releases']:
			print('local    %-9s %s, %d bytes, sha256 %s' % (r['variant'], r['name'], r['size'], r['sha256']))
		for n in notes:
			print('skipped  %s' % n)
		if not cat['releases']:
			print('local    no build found under %s/build/dm32*/ yet: the published images are offered until one '
			      'appears (run tools/build_current.py)' % a.tree)
	server = ThreadingHTTPServer(('127.0.0.1', a.port), make_handler(root, builds, a.hosted_only))
	print('serving  %s (flasher %s) on http://localhost:%d/' % (root, FLASHER_PIN[:12], a.port))
	print('open     http://localhost:%d/en/flash/ (English) or http://localhost:%d/flash/ in Chrome; Ctrl-C stops'
	      % (a.port, a.port))
	try:
		server.serve_forever()
	except KeyboardInterrupt:
		pass
	finally:
		server.server_close()
	return 0


if __name__ == '__main__':
	sys.exit(main())
