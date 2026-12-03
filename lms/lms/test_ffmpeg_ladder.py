"""Standalone tests for lms.lms.ffmpeg_ladder — no frappe site required.

Runs anywhere from the repo root: ``python3 -m unittest lms.lms.test_ffmpeg_ladder``.

Three layers of evidence:

1. ``TestBuildKeyMaterial`` / ``TestArgvBuilders`` — pure behaviour: key
   material on disk and the exact ffmpeg/ffprobe argv lists, no binaries.
2. ``TestTranscodeFakeRun`` — the ``run`` seam: a fake subprocess runner that
   creates the files each argv would have produced, proving transcode()'s
   orchestration (probe → poster → ladder → output verification).
3. ``TestRealFfmpegIntegration`` — skipped unless ffmpeg/ffprobe are on PATH;
   transcodes a generated 1s clip for real and proves the AES-128 loop closes
   by decrypting the playlist back through ffprobe with the key file.
"""

import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from lms.lms.ffmpeg_ladder import (
	KEY_BYTES,
	KEY_URI,
	LADDER,
	MASTER_NAME,
	POSTER_NAME,
	build_key_material,
	build_ladder_argv,
	build_poster_argv,
	build_probe_argv,
	transcode,
)

ASSET = "MA-2026-00042"


class BaseWithTempDir(unittest.TestCase):
	def setUp(self):
		self.base = Path(tempfile.mkdtemp(prefix="media-ladder-"))
		self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)


class TestBuildKeyMaterial(BaseWithTempDir):
	def test_key_is_16_random_bytes_written_outside_the_asset_tree(self):
		key, key_file, _iv, _contents = build_key_material(ASSET, base=self.base)
		other_base = Path(tempfile.mkdtemp(prefix="media-ladder-other-"))
		self.addCleanup(shutil.rmtree, other_base, ignore_errors=True)
		self.assertEqual(len(key), KEY_BYTES)
		self.assertEqual(key_file, self.base / "keys" / f"{ASSET}.bin")
		self.assertEqual(key_file.read_bytes(), key)
		self.assertNotEqual(key, build_key_material(ASSET, base=other_base)[0])
		self.assertFalse(key_file.is_relative_to(self.base / ASSET))

	def test_key_file_mode_is_600(self):
		_key, key_file, _iv, _contents = build_key_material(ASSET, base=self.base)
		self.assertEqual(stat.S_IMODE(key_file.stat().st_mode), 0o600)

	def test_iv_is_32_hex_characters(self):
		_key, _path, iv_hex, _contents = build_key_material(ASSET, base=self.base)
		self.assertEqual(len(iv_hex), 2 * KEY_BYTES)
		int(iv_hex, 16)  # raises unless purely hexadecimal

	def test_key_info_contents_reference_placeholder_uri_key_path_and_iv(self):
		_key, key_file, iv_hex, contents = build_key_material(ASSET, base=self.base)
		self.assertEqual(contents.splitlines(), [KEY_URI, str(key_file), iv_hex])

	def test_existing_valid_key_is_reused_with_a_fresh_iv(self):
		first_key, _path, first_iv, _contents = build_key_material(ASSET, base=self.base)
		second_key, _path2, second_iv, _contents2 = build_key_material(ASSET, base=self.base)
		self.assertEqual(second_key, first_key)
		self.assertNotEqual(second_iv, first_iv)

	def test_short_or_corrupt_key_file_is_regenerated(self):
		key_file = self.base / "keys" / f"{ASSET}.bin"
		key_file.parent.mkdir(parents=True)
		key_file.write_bytes(b"junk")
		key, key_file, _iv, _contents = build_key_material(ASSET, base=self.base)
		self.assertEqual(key_file.read_bytes(), key)
		self.assertEqual(len(key), KEY_BYTES)


class TestArgvBuilders(BaseWithTempDir):
	def setUp(self):
		super().setUp()
		self.original = self.base / "original.mp4"
		self.hls = self.base / "hls"
		self.key_info = self.base / "key_info"

	def _pairs(self, argv):
		return list(zip(argv, argv[1:], strict=False))

	def test_ladder_argv_carries_all_three_rungs(self):
		argv = build_ladder_argv(self.original, self.hls, self.key_info)
		filter_complex = argv[argv.index("-filter_complex") + 1]
		stream_map = argv[argv.index("-var_stream_map") + 1]
		for index, (name, height, bitrate) in enumerate(LADDER):
			with self.subTest(rung=name):
				self.assertIn(f"scale=-2:{height},format=yuv420p", filter_complex)
				self.assertIn(f"name:{name}", stream_map)
				self.assertIn((f"-b:v:{index}", bitrate), self._pairs(argv))

	def test_ladder_argv_pins_yuv420p_on_every_rung(self):
		# A 10-bit / 4:2:2 / 4:4:4 source (HDR iPhone footage is 10-bit by
		# default) would otherwise transcode into High 10 / 4:4:4 H.264 that
		# desktop browsers cannot decode — Ready but undecodable. Every rung's
		# chain must convert to 8-bit 4:2:0 before its labeled output.
		argv = build_ladder_argv(self.original, self.hls, self.key_info)
		filter_complex = argv[argv.index("-filter_complex") + 1]
		self.assertEqual(filter_complex.count("format=yuv420p"), len(LADDER))
		for index in range(len(LADDER)):
			self.assertIn(f",format=yuv420p[out{index}]", filter_complex)

	def test_ladder_argv_flags(self):
		argv = build_ladder_argv(self.original, self.hls, self.key_info)
		pairs = self._pairs(argv)
		self.assertIn(("-hls_key_info_file", str(self.key_info)), pairs)
		self.assertIn(("-master_pl_name", MASTER_NAME), pairs)
		self.assertIn(("-hls_time", "6"), pairs)
		self.assertIn(("-hls_playlist_type", "vod"), pairs)
		self.assertIn(("-preset", "veryfast"), pairs)
		self.assertIn(("-c:v", "libx264"), pairs)
		self.assertIn(("-c:a", "aac"), pairs)
		self.assertIn(("-y", "-hide_banner"), pairs)

	def test_ladder_argv_writes_outputs_into_hls_dir(self):
		argv = build_ladder_argv(self.original, self.hls, self.key_info)
		self.assertEqual(argv[-1], str(self.hls / "%v.m3u8"))
		self.assertIn(str(self.hls / "%v_seg_%04d.ts"), argv)

	def test_ladder_argv_maps_video_and_audio_per_rung(self):
		argv = build_ladder_argv(self.original, self.hls, self.key_info)
		for index in range(len(LADDER)):
			self.assertIn("-map", argv)
			self.assertIn(f"[out{index}]", argv)
		self.assertEqual(argv.count("-map"), 2 * len(LADDER))
		self.assertEqual(argv.count("0:a:0"), len(LADDER))

	def test_poster_argv_seeks_and_extracts_one_frame(self):
		poster = self.hls / POSTER_NAME
		argv = build_poster_argv(self.original, poster, 1.0)
		pairs = self._pairs(argv)
		self.assertIn(("-ss", "1.000"), pairs)
		self.assertIn(("-frames:v", "1"), pairs)
		self.assertEqual(argv[-1], str(poster))

	def test_probe_argv_asks_for_format_duration(self):
		argv = build_probe_argv(self.original)
		self.assertEqual(argv[0], "ffprobe")
		self.assertIn(("-show_entries", "format=duration"), self._pairs(argv))
		self.assertEqual(argv[-1], str(self.original))


class _FakeRunner:
	"""Subprocess stand-in: creates the files each argv would have produced."""

	def __init__(self, probe_stdout="1.234000", ladder_returncode=0, create_outputs=True):
		self.probe_stdout = probe_stdout
		self.ladder_returncode = ladder_returncode
		self.create_outputs = create_outputs
		self.argvs = []
		self.timeouts = []

	def __call__(self, argv, timeout=None):
		self.argvs.append(list(argv))
		self.timeouts.append(timeout)
		program = Path(argv[0]).name
		if program == "ffprobe":
			return subprocess.CompletedProcess(argv, 0, stdout=self.probe_stdout, stderr="")
		if self.ladder_returncode != 0:
			return subprocess.CompletedProcess(
				argv, self.ladder_returncode, stdout="", stderr="boom: no such filter"
			)
		if "-var_stream_map" in argv:
			if self.create_outputs:
				self._create_ladder_outputs(argv)
			return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
		if "-frames:v" in argv:
			if self.create_outputs:
				self._create_poster(argv)
			return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
		raise AssertionError(f"unexpected argv: {argv}")

	def _output_dir(self, argv):
		return Path(argv[-1]).parent

	def _create_ladder_outputs(self, argv):
		hls = self._output_dir(argv)
		(hls / MASTER_NAME).write_text("#EXTM3U\nfake-master\n")
		for name, _height, _bitrate in LADDER:
			(hls / f"{name}.m3u8").write_text(f'#EXT-X-KEY:METHOD=AES-128,URI="{KEY_URI}",IV=0xfake\n')
			(hls / f"{name}_seg_0000.ts").write_bytes(b"\x47" + b"\x00" * 187)

	def _create_poster(self, argv):
		self._output_dir(argv).joinpath(POSTER_NAME).write_bytes(b"fake-poster")


class TestTranscodeFakeRun(BaseWithTempDir):
	def setUp(self):
		super().setUp()
		self.original = self.base / "original.mp4"
		self.original.write_bytes(b"fake-video")
		self.hls = self.base / "hls"
		self.key_info = self.base / "key_info"
		self.key_info.write_text("playback\n/tmp/never-opened\n00\n")

	def test_returns_duration_from_fake_probe(self):
		runner = _FakeRunner(probe_stdout="1.234000\n")
		result = transcode(self.original, self.hls, self.key_info, run=runner)
		self.assertEqual(result, {"duration_seconds": 1.234})

	def test_runs_probe_poster_and_ladder_in_order(self):
		runner = _FakeRunner()
		transcode(self.original, self.hls, self.key_info, run=runner)
		programs = [Path(argv[0]).name for argv in runner.argvs]
		self.assertEqual(programs, ["ffprobe", "ffmpeg", "ffmpeg"])

	def test_every_subprocess_runs_under_a_timeout_ladder_scaled_by_duration(self):
		# A wedged ffmpeg must never hold a long-queue worker forever: probe
		# and poster get a flat 120s cap, the ladder max(600s, 20x duration).
		short = _FakeRunner(probe_stdout="1.234000\n")
		transcode(self.original, self.hls, self.key_info, run=short)
		long_clip = _FakeRunner(probe_stdout="90.000000\n")
		transcode(self.original, self.hls / "long", self.key_info, run=long_clip)
		self.assertEqual(short.timeouts, [120, 120, 600])
		self.assertEqual(long_clip.timeouts, [120, 120, 1800])

	def test_timeout_expired_propagates_for_the_job_to_fail_the_asset(self):
		# subprocess.run kills the child on expiry; TimeoutExpired must escape
		# transcode untouched (it subclasses Exception) so media_transcode's
		# failure path marks the asset Failed and clears the tree.
		def wedge(argv, timeout=None):
			if Path(argv[0]).name == "ffprobe":
				return subprocess.CompletedProcess(argv, 0, stdout="1.0\n", stderr="")
			raise subprocess.TimeoutExpired(argv, timeout)

		with self.assertRaises(subprocess.TimeoutExpired):
			transcode(self.original, self.hls, self.key_info, run=wedge)

	def test_poster_seeks_no_later_than_half_the_clip(self):
		runner = _FakeRunner(probe_stdout="0.800000\n")  # shorter than the 1s mark
		transcode(self.original, self.hls, self.key_info, run=runner)
		poster_argv = runner.argvs[1]
		self.assertLessEqual(float(poster_argv[poster_argv.index("-ss") + 1]), 0.4)

	def test_outputs_are_on_disk_after_a_successful_run(self):
		transcode(self.original, self.hls, self.key_info, run=_FakeRunner())
		self.assertTrue((self.hls / MASTER_NAME).is_file())
		for name, _height, _bitrate in LADDER:
			self.assertTrue((self.hls / f"{name}.m3u8").is_file(), name)
			self.assertTrue(list(self.hls.glob(f"{name}_seg_*.ts")), name)
		self.assertTrue((self.hls / POSTER_NAME).is_file())

	def test_nonzero_exit_raises_with_stderr_in_message(self):
		runner = _FakeRunner(ladder_returncode=1)
		with self.assertRaises(RuntimeError) as raised:
			transcode(self.original, self.hls, self.key_info, run=runner)
		self.assertIn("boom: no such filter", str(raised.exception))

	def test_exit_zero_with_missing_outputs_still_raises(self):
		# ffmpeg 8 observed exiting 0 while segment writing failed — the
		# playlist-only tree must never be reported as a successful transcode.
		runner = _FakeRunner(create_outputs=False)
		with self.assertRaises(RuntimeError) as raised:
			transcode(self.original, self.hls, self.key_info, run=runner)
		self.assertIn("missing", str(raised.exception))

	def test_unparseable_duration_raises(self):
		for stdout in ("N/A\n", "", "format=duration\n1.0\nnot-a-float\n"):
			with self.subTest(stdout=stdout), self.assertRaises(RuntimeError):
				transcode(self.original, self.hls, self.key_info, run=_FakeRunner(probe_stdout=stdout))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe not on PATH")
class TestRealFfmpegIntegration(BaseWithTempDir):
	"""Real-behaviour evidence: transcode a generated 1s clip with real ffmpeg."""

	def setUp(self):
		super().setUp()
		self.original = self.base / "clip.mp4"
		generated = subprocess.run(
			[
				"ffmpeg",
				"-y",
				"-hide_banner",
				"-loglevel",
				"error",
				"-f",
				"lavfi",
				"-i",
				"testsrc2=size=1920x1080:rate=25:duration=1",
				"-f",
				"lavfi",
				"-i",
				"sine=frequency=440:duration=1",
				"-c:v",
				"libx264",
				"-preset",
				"ultrafast",
				"-pix_fmt",
				"yuv420p",
				"-c:a",
				"aac",
				"-shortest",
				str(self.original),
			],
			capture_output=True,
			text=True,
		)
		self.assertEqual(generated.returncode, 0, generated.stderr)

	def test_transcode_encrypts_and_lands_every_output(self):
		hls = self.base / "hls"
		_key, key_file, iv_hex, key_info_contents = build_key_material(ASSET, base=self.base)
		key_info_path = self.base / "key_info"
		key_info_path.write_text(key_info_contents)

		result = transcode(self.original, hls, key_info_path)

		self.assertAlmostEqual(result["duration_seconds"], 1.0, delta=0.25)
		self.assertTrue((hls / MASTER_NAME).is_file())
		for name, _height, _bitrate in LADDER:
			self.assertTrue((hls / f"{name}.m3u8").is_file(), name)
			self.assertTrue(list(hls.glob(f"{name}_seg_*.ts")), f"no segments for {name}")
		self.assertGreater((hls / POSTER_NAME).stat().st_size, 0)

		master = (hls / MASTER_NAME).read_text()
		variant = (hls / "1080p.m3u8").read_text()
		for name, _height, _bitrate in LADDER:
			self.assertIn(f"{name}.m3u8", master)
		self.assertIn(f'URI="{KEY_URI}"', variant)
		self.assertIn(f"IV=0x{iv_hex}", variant)

		# The AES loop closes: ffprobe decrypts the playlist when the key URI
		# points at the real key file, so key, IV and segments are coherent.
		probe_playlist = hls / "decrypt-probe.m3u8"
		probe_playlist.write_text(variant.replace(f'URI="{KEY_URI}"', f'URI="{key_file}"'))
		probe = subprocess.run(
			[
				"ffprobe",
				"-v",
				"error",
				"-allowed_extensions",
				"ALL",
				"-show_entries",
				"format=duration",
				"-of",
				"default=noprint_wrappers=1:nokey=1",
				str(probe_playlist),
			],
			capture_output=True,
			text=True,
		)
		self.assertEqual(probe.returncode, 0, probe.stderr)
		self.assertAlmostEqual(float(probe.stdout.strip()), 1.0, delta=0.25)

	def test_transcode_is_idempotent_across_runs(self):
		hls = self.base / "hls"
		_key, _key_file, _iv, contents = build_key_material(ASSET, base=self.base)
		key_info_path = self.base / "key_info"
		key_info_path.write_text(contents)
		transcode(self.original, hls, key_info_path)
		first_master = (hls / MASTER_NAME).read_text()
		key_info_path.write_text(build_key_material(ASSET, base=self.base)[3])
		shutil.rmtree(hls)
		transcode(self.original, hls, key_info_path)
		self.assertTrue((hls / MASTER_NAME).is_file())
		self.assertEqual((hls / MASTER_NAME).read_text().splitlines(), first_master.splitlines())

	def test_ten_bit_source_lands_as_browser_decodable_yuv420p(self):
		"""The format=yuv420p pin, end to end: a 10-bit source (HDR iPhone
		default) must come out as 8-bit 4:2:0 — without the pin libx264 keeps
		High 10 profile, which desktop browsers cannot decode."""
		ten_bit = self.base / "ten-bit.mkv"
		generated = subprocess.run(
			[
				"ffmpeg",
				"-y",
				"-hide_banner",
				"-loglevel",
				"error",
				"-f",
				"lavfi",
				"-i",
				"testsrc2=size=1280x720:rate=25:duration=1",
				"-f",
				"lavfi",
				"-i",
				"sine=frequency=440:duration=1",
				# ffv1 writes 10-bit natively, so the source is genuinely
				# yuv420p10le without depending on a 10-bit libx264 build.
				"-c:v",
				"ffv1",
				"-pix_fmt",
				"yuv420p10le",
				"-c:a",
				"aac",
				"-shortest",
				str(ten_bit),
			],
			capture_output=True,
			text=True,
		)
		self.assertEqual(generated.returncode, 0, generated.stderr)
		source_pix_fmt = subprocess.run(
			[
				"ffprobe",
				"-v",
				"error",
				"-select_streams",
				"v:0",
				"-show_entries",
				"stream=pix_fmt",
				"-of",
				"default=noprint_wrappers=1:nokey=1",
				str(ten_bit),
			],
			capture_output=True,
			text=True,
		)
		self.assertEqual(source_pix_fmt.stdout.strip(), "yuv420p10le")

		hls = self.base / "hls-10bit"
		_key, key_file, _iv, contents = build_key_material(ASSET, base=self.base)
		key_info_path = self.base / "key_info"
		key_info_path.write_text(contents)
		transcode(ten_bit, hls, key_info_path)

		# Decrypt through the playlist (the AES loop of the sibling test) and
		# read the encoded rung's pixel format back.
		variant = (hls / "1080p.m3u8").read_text()
		probe_playlist = hls / "decrypt-probe.m3u8"
		probe_playlist.write_text(variant.replace(f'URI="{KEY_URI}"', f'URI="{key_file}"'))
		probe = subprocess.run(
			[
				"ffprobe",
				"-v",
				"error",
				"-allowed_extensions",
				"ALL",
				"-select_streams",
				"v:0",
				"-show_entries",
				"stream=pix_fmt",
				"-of",
				"default=noprint_wrappers=1:nokey=1",
				str(probe_playlist),
			],
			capture_output=True,
			text=True,
		)
		self.assertEqual(probe.returncode, 0, probe.stderr)
		pix_fmts = probe.stdout.split()
		self.assertTrue(pix_fmts)
		# Whatever ffprobe reports for the encrypted rungs, every video stream
		# must be plain 8-bit 4:2:0 — never a 10-bit/4:4:4 sibling.
		for pix_fmt in pix_fmts:
			self.assertEqual(pix_fmt, "yuv420p")


if __name__ == "__main__":
	unittest.main()
