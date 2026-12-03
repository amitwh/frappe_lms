"""AES-128 HLS transcode ladder around ffmpeg — frappe-free on purpose.

``build_key_material`` mints (or reuses) the asset's 16-byte AES key at
``<base>/keys/<asset>.bin`` — B1's ``media_paths.key_path``, deliberately
outside every asset dir so no serving code can ever walk into it — plus a
fresh IV, and returns the contents of ffmpeg's key-info file::

	playback
	<path of the key file>
	<32 hex chars — the IV>

Line 1 is the KEYURI placeholder ``playback``: it is the literal string that
lands in every variant playlist's ``#EXT-X-KEY`` line, which task B5's
playlist rewriter swaps for the token-gated key endpoint. The IV is plain
hex (no ``0x``): ffmpeg's crypto option parses it as a binary option and
rejects the prefixed form, while the playlist itself gets ``IV=0x<iv>``.

An already-written 16-byte key is reused, with a fresh IV. Two transcode
jobs racing on one asset then encrypt with the *same* key, so whichever
playlist tree the single rename lands last is still decryptable with the
one key on disk; regenerating the key per run would break that pairing.

``transcode`` drives three subprocesses — ffprobe for the duration, ffmpeg
for the poster frame, ffmpeg for the ladder itself — each under a wall-clock
timeout, through one injectable ``run(argv, timeout)`` so tests can fake the
filesystem effects. The ladder is a
single invocation: a ``split`` filter chain scales the source to each rung
of LADDER, libx264/aac encodes every rung and the HLS muxer writes AES-128
segments, one variant playlist per rung and ``master.m3u8``. ffmpeg exits 0
even when segment writing failed mid-run (observed on ffmpeg 8.0.1 with a
bad key-info file: playlists appeared, segments did not, exit code 0), so
after a successful-looking run every expected output is verified on disk
before the caller hears "done".
"""

import math
import os
import secrets
import subprocess
from collections.abc import Callable
from pathlib import Path

from lms.lms.media_paths import key_path

KEY_BYTES = 16
"""AES-128 key size in bytes."""

KEY_URI = "playback"
"""URI placeholder written into the playlists; B5 rewrites it to the key endpoint."""

SEGMENT_SECONDS = "6"
AUDIO_BITRATE = "128k"
PRESET = "veryfast"
POSTER_AT_SECONDS = 1.0
"""Where in the clip the poster frame is taken from."""

QUICK_TIMEOUT_SECONDS = 120
"""Wall-clock cap for the ffprobe call and the single-frame poster run."""

LADDER_TIMEOUT_FLOOR_SECONDS = 600
"""Minimum wall-clock cap for the ladder, however short the clip."""

LADDER_TIMEOUT_PER_SOURCE_SECOND = 20
"""Ladder wall-clock allowance per source second — generous headroom over
the few-times-realtime of a three-rung veryfast encode."""

POSTER_NAME = "poster.jpg"
MASTER_NAME = "master.m3u8"

LADDER = (
	("1080p", 1080, "4500k"),
	("720p", 720, "2500k"),
	("480p", 480, "900k"),
)
"""(variant name, height, video bitrate) — the three rungs of the ladder."""

_STDERR_TAIL = 500
"""How much of a failed command's stderr travels into the raised error."""


def _default_run(argv: list[str], timeout: float) -> subprocess.CompletedProcess:
	# subprocess.run kills the child when the cap is hit; the TimeoutExpired
	# it then raises flows to the job's failure path like any ffmpeg error,
	# so a wedged binary can never hold a queue worker indefinitely.
	return subprocess.run(argv, capture_output=True, text=True, check=False, timeout=timeout)


def build_key_material(asset_name: str, base: Path | None = None) -> tuple[bytes, Path, str, str]:
	"""Write (or reuse) the AES key and return ``(key, key_path, iv_hex, key_info)``.

	``key_info`` is the full text of ffmpeg's ``-hls_key_info_file``: the
	``playback`` URI placeholder, the key file's path and the IV, one per line.
	"""
	path = key_path(asset_name, base)
	path.parent.mkdir(parents=True, exist_ok=True)
	key = path.read_bytes() if path.is_file() and path.stat().st_size == KEY_BYTES else b""
	if not key:  # missing, or truncated/corrupt from an old crash
		key = secrets.token_bytes(KEY_BYTES)
		descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
		with os.fdopen(descriptor, "wb") as target:
			target.write(key)
	path.chmod(0o600)
	iv_hex = secrets.token_hex(KEY_BYTES)
	return key, path, iv_hex, f"{KEY_URI}\n{path}\n{iv_hex}\n"


def build_probe_argv(original: Path) -> list[str]:
	"""ffprobe argv whose stdout is the clip's duration as a bare float."""
	return [
		"ffprobe",
		"-v",
		"error",
		"-show_entries",
		"format=duration",
		"-of",
		"default=noprint_wrappers=1:nokey=1",
		str(original),
	]


def build_poster_argv(original: Path, poster_path: Path, at_seconds: float) -> list[str]:
	"""ffmpeg argv extracting one frame at ``at_seconds`` into ``poster_path``."""
	return [
		"ffmpeg",
		"-y",
		"-hide_banner",
		"-loglevel",
		"error",
		"-ss",
		f"{at_seconds:.3f}",
		"-i",
		str(original),
		"-frames:v",
		"1",
		"-q:v",
		"2",
		str(poster_path),
	]


def build_ladder_argv(original: Path, hls_dir: Path, key_info_path: Path) -> list[str]:
	"""ffmpeg argv transcoding ``original`` into the encrypted HLS ladder.

	One invocation produces every rung: the filter chain splits the source
	video and scales a copy per rung, ``-var_stream_map`` names the three
	outputs (1080p/720p/480p), and the HLS muxer encrypts the segments with
	the key-info file while ``-master_pl_name`` writes the master playlist.
	Segment and playlist names embed the variant name (``%v``), so all files
	land flat in ``hls_dir`` with distinct, URL-safe names.
	"""
	split = f"[0:v]split={len(LADDER)}" + "".join(f"[v{index}]" for index in range(len(LADDER)))
	# format=yuv420p pins every rung to 8-bit 4:2:0 before libx264 encodes it:
	# a 10-bit or 4:2:2/4:4:4 source (HDR iPhone footage is 10-bit by default
	# since the iPhone 12) would otherwise transcode into High 10 / 4:4:4 H.264
	# that desktop browsers cannot decode — an asset that reaches Ready but
	# never plays.
	rungs = ";".join(
		f"[v{index}]scale=-2:{height},format=yuv420p[out{index}]"
		for index, (_n, height, _b) in enumerate(LADDER)
	)
	stream_map = " ".join(f"v:{index},a:{index},name:{name}" for index, (name, _h, _b) in enumerate(LADDER))

	argv = [
		"ffmpeg",
		"-y",
		"-hide_banner",
		"-loglevel",
		"error",
		"-i",
		str(original),
		"-filter_complex",
		f"{split};{rungs}",
	]
	for index, (_name, _height, bitrate) in enumerate(LADDER):
		argv += ["-map", f"[out{index}]", "-map", "0:a:0", f"-b:v:{index}", bitrate]
	argv += [
		"-c:v",
		"libx264",
		"-preset",
		PRESET,
		"-c:a",
		"aac",
		"-b:a",
		AUDIO_BITRATE,
		"-f",
		"hls",
		"-hls_time",
		SEGMENT_SECONDS,
		"-hls_playlist_type",
		"vod",
		"-hls_key_info_file",
		str(key_info_path),
		"-hls_segment_filename",
		str(hls_dir / "%v_seg_%04d.ts"),
		"-master_pl_name",
		MASTER_NAME,
		"-var_stream_map",
		stream_map,
		str(hls_dir / "%v.m3u8"),
	]
	return argv


def _stderr_tail(completed: subprocess.CompletedProcess) -> str:
	return (completed.stderr or "")[-_STDERR_TAIL:]


def _raise_if_failed(argv: list[str], completed: subprocess.CompletedProcess) -> None:
	if completed.returncode != 0:
		raise RuntimeError(
			f"{Path(argv[0]).name} failed with exit code {completed.returncode}: {_stderr_tail(completed)}"
		)


def _ladder_timeout(duration_seconds: float) -> float:
	"""Wall-clock cap for the ladder, growing with clip length but finite."""
	return max(LADDER_TIMEOUT_FLOOR_SECONDS, duration_seconds * LADDER_TIMEOUT_PER_SOURCE_SECOND)


def _probe_duration(original: Path, runner: Callable) -> float:
	probe_argv = build_probe_argv(original)
	completed = runner(probe_argv, timeout=QUICK_TIMEOUT_SECONDS)
	_raise_if_failed(probe_argv, completed)
	try:
		duration = float(completed.stdout.strip().splitlines()[-1])
	except (IndexError, ValueError) as exc:
		raise RuntimeError(
			f"ffprobe did not report a duration for {original}: "
			f"stdout {completed.stdout!r}, stderr {_stderr_tail(completed)!r}"
		) from exc
	if not math.isfinite(duration) or duration <= 0:
		raise RuntimeError(f"ffprobe reported a non-positive duration {duration!r} for {original}")
	return duration


def _verify_outputs(hls_dir: Path, completed: subprocess.CompletedProcess) -> None:
	"""Refuse a run that claims success but did not write the full ladder."""
	missing = [name for name in (MASTER_NAME, POSTER_NAME) if not (hls_dir / name).is_file()]
	for name, _height, _bitrate in LADDER:
		if not (hls_dir / f"{name}.m3u8").is_file():
			missing.append(f"{name}.m3u8")
		elif not list(hls_dir.glob(f"{name}_seg_*.ts")):
			missing.append(f"{name}_seg_*.ts")
	if missing:
		raise RuntimeError(
			f"ffmpeg exited 0 but the HLS tree of {hls_dir} is missing {', '.join(missing)}; "
			f"stderr: {_stderr_tail(completed)}"
		)


def transcode(
	original: Path,
	hls_dir: Path,
	key_info_path: Path,
	run: Callable[..., subprocess.CompletedProcess] | None = None,
) -> dict:
	"""Transcode ``original`` into the encrypted ladder under ``hls_dir``.

	Runs ffprobe (duration), ffmpeg (poster) and ffmpeg (ladder) through
	``run``, defaulting to the real binaries — each under a wall-clock
	timeout, flat for the quick calls and duration-scaled for the ladder, so
	a wedged binary surfaces as ``TimeoutExpired`` instead of holding the
	worker forever. Verifies every expected output landed on disk and returns
	``{"duration_seconds": float}``.
	"""
	runner = _default_run if run is None else run
	original, hls_dir = Path(original), Path(hls_dir)
	hls_dir.mkdir(parents=True, exist_ok=True)

	duration = _probe_duration(original, runner)
	# A clip shorter than the poster mark has no frame there; take one from
	# its middle instead so short uploads still get a poster.
	poster_at = min(POSTER_AT_SECONDS, duration / 2)
	poster_argv = build_poster_argv(original, hls_dir / POSTER_NAME, poster_at)
	_raise_if_failed(poster_argv, runner(poster_argv, timeout=QUICK_TIMEOUT_SECONDS))

	ladder_argv = build_ladder_argv(original, hls_dir, key_info_path)
	ladder_completed = runner(ladder_argv, timeout=_ladder_timeout(duration))
	_raise_if_failed(ladder_argv, ladder_completed)
	_verify_outputs(hls_dir, ladder_completed)

	return {"duration_seconds": duration}
