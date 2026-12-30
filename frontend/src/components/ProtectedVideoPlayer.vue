<template>
	<div
		v-if="asset"
		data-protected-video
		ref="containerRef"
		class="relative overflow-hidden rounded-7 bg-black-overlay-950 text-white group"
		@contextmenu.prevent
	>
		<video
			ref="videoRef"
			class="block w-full"
			:poster="poster"
			playsinline
			disablepictureinpicture
			@contextmenu.prevent
			@click="togglePlay"
			@play="playing = true"
			@pause="onPause"
			@ended="onEnded"
			@timeupdate="syncTime"
			@loadedmetadata="syncDuration"
			@durationchange="syncDuration"
			@error="onVideoError"
		>
			<!-- Captions ride the same token gate as the segments: one track
			     element for the active language only, keyed so a switch
			     re-creates it and the browser fetches the gated URL afresh.
			     Absent entirely until the learner picks a language. -->
			<track
				v-if="activeCaptionTrack"
				:key="activeCaptionTrack.language_code"
				kind="subtitles"
				:srclang="activeCaptionTrack.language_code"
				:label="activeCaptionTrack.label"
				:src="safeUrl(activeCaptionTrack?.url)"
			/>
		</video>

		<!-- Forensic watermark: the learner's own identity, faint, untouchable
		     and drifting, so a screen recording always carries it. -->
		<div
			v-if="watermarkText"
			data-wm
			:data-wm-pos="watermarkPos"
			aria-hidden="true"
			class="pointer-events-none absolute z-10 select-none whitespace-nowrap text-sm font-medium text-white"
			:style="[
				WATERMARK_POSITIONS[watermarkPos],
				{ opacity: WATERMARK_OPACITY },
			]"
		>
			{{ watermarkText }}
		</div>

		<div
			v-if="status === 'loading'"
			class="absolute inset-0 z-20 grid place-items-center bg-surface-gray-2/80"
		>
			<span class="text-p-sm text-ink-gray-7">
				{{ __('Loading video…') }}
			</span>
		</div>

		<div
			v-else-if="status === 'error'"
			role="alert"
			class="absolute inset-0 z-20 grid place-items-center bg-surface-gray-2/90"
		>
			<div class="flex max-w-sm flex-col items-center gap-3 p-4 text-center">
				<span
					class="lucide-circle-alert size-5 text-ink-gray-6"
					aria-hidden="true"
				/>
				<span class="text-p-sm text-ink-gray-8">{{ errorText }}</span>
				<Button :label="__('Try again')" @click="retry" />
			</div>
		</div>

		<div
			v-else-if="status === 'preview'"
			class="absolute inset-0 z-20 grid place-items-center bg-surface-gray-2/80"
		>
			<span class="text-p-sm text-ink-gray-7">
				{{ __('Protected video: {0}').format(asset) }}
			</span>
		</div>

		<!-- The transport: one row on a pointer-sized screen; on a phone it wraps
		     into two — the seek slider takes the top row (ordered ahead of play)
		     and the buttons share the row under it, so nothing clips at 360px.
		     max-sm only: desktop layout is untouched. -->
		<div
			v-else
			class="absolute bottom-0 start-0 end-0 z-20 mx-auto flex items-center gap-x-2 bg-gradient-to-b from-transparent to-black-overlay-700 px-1 py-2 rounded-5 max-sm:flex-wrap max-sm:gap-y-2"
			:class="{
				'invisible group-hover:visible group-focus-within:visible [@media(hover:none)]:visible':
					playing,
			}"
		>
			<Button
				variant="ghost"
				class="hover:bg-transparent max-sm:!h-11 max-sm:!w-11"
				:label="playing ? __('Pause') : __('Play')"
				:aria-label="playing ? __('Pause') : __('Play')"
				@click="togglePlay"
			>
				<template #icon>
					<span
						:class="playing ? 'lucide-pause' : 'lucide-play'"
						class="size-5 text-white"
						aria-hidden="true"
					></span>
				</template>
			</Button>

			<div
				class="relative flex w-full min-w-0 flex-1 items-center max-sm:order-first max-sm:min-w-full"
			>
				<input
					type="range"
					min="0"
					:max="duration || 0"
					step="0.1"
					:value="currentTime"
					:aria-label="__('Seek')"
					class="duration-slider h-1 w-full max-sm:h-2"
					@input="seekTo(($event.target as HTMLInputElement).value)"
				/>
			</div>

			<span
				class="shrink-0 whitespace-nowrap text-sm-medium text-white max-sm:text-xs"
			>
				{{ formatSeconds(currentTime) }} / {{ formatSeconds(duration) }}
			</span>

			<Button
				variant="ghost"
				class="hover:bg-transparent max-sm:!h-11 max-sm:!w-11"
				:label="muted ? __('Unmute') : __('Mute')"
				:aria-label="muted ? __('Unmute') : __('Mute')"
				@click="toggleMute"
			>
				<template #icon>
					<span
						:class="
							muted || volume === 0 ? 'lucide-volume-x' : 'lucide-volume-2'
						"
						class="size-5 text-white"
						aria-hidden="true"
					></span>
				</template>
			</Button>

			<input
				type="range"
				min="0"
				max="1"
				step="0.05"
				:value="volume"
				:aria-label="__('Volume')"
				class="duration-slider h-1 w-16 max-sm:h-2 max-sm:w-14"
				@input="setVolumeFromInput(($event.target as HTMLInputElement).value)"
			/>

			<select
				:aria-label="__('Playback speed')"
				:value="playbackRate"
				class="shrink-0 rounded-5 border-0 bg-transparent text-sm-medium text-white outline-none max-sm:min-h-11 max-sm:px-2"
				@change="setSpeed(($event.target as HTMLSelectElement).value)"
			>
				<option v-for="speed in SPEED_OPTIONS" :key="speed" :value="speed">
					{{ speed }}x
				</option>
			</select>

			<div v-if="captionTracks.length" ref="ccRef" class="relative shrink-0">
				<Button
					data-cc-toggle
					variant="ghost"
					class="hover:bg-transparent max-sm:!h-11 max-sm:!w-11"
					:label="__('Subtitles')"
					:aria-label="__('Subtitles')"
					aria-haspopup="menu"
					:aria-expanded="captionMenuOpen"
					@click="toggleCaptionMenu"
				>
					<template #icon>
						<span
							class="lucide-captions size-5 text-white"
							aria-hidden="true"
						></span>
					</template>
				</Button>

				<div
					v-if="captionMenuOpen"
					data-cc-menu
					role="menu"
					:aria-label="__('Subtitles')"
					class="absolute bottom-full end-0 z-30 mb-2 flex min-w-40 flex-col rounded-6 border border-outline-gray-2 bg-surface-base p-1 shadow-xl"
				>
					<button
						type="button"
						role="menuitemradio"
						:aria-checked="activeCaption === null"
						class="flex w-full items-center rounded-4 px-2.5 py-1.5 text-left text-p-sm text-ink-gray-8 hover:bg-surface-gray-2"
						@click="chooseCaption(null)"
					>
						{{ __('Off') }}
					</button>
					<button
						v-for="track in captionTracks"
						:key="track.language_code"
						type="button"
						role="menuitemradio"
						:aria-checked="activeCaption === track.language_code"
						class="flex w-full items-center rounded-4 px-2.5 py-1.5 text-left text-p-sm text-ink-gray-8 hover:bg-surface-gray-2"
						:class="
							activeCaption === track.language_code ? 'bg-surface-gray-3' : ''
						"
						@click="chooseCaption(track.language_code)"
					>
						{{ track.label }}
					</button>
				</div>
			</div>

			<Button
				variant="ghost"
				class="hover:bg-transparent max-sm:!h-11 max-sm:!w-11"
				:label="__('Toggle fullscreen')"
				:aria-label="__('Toggle fullscreen')"
				@click="toggleFullscreen"
			>
				<template #icon>
					<span
						class="lucide-maximize size-5 text-white"
						aria-hidden="true"
					></span>
				</template>
			</Button>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, inject, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Button } from 'frappe-ui'
import { formatSeconds } from '@/utils/format'
import { safeUrl } from '@/utils/safeUrl'
import {
	errorMessage as errorTextFor,
	fetchMediaPlaylist,
	HLS_MIME,
	isAuthFailure,
	playlistObjectUrl,
} from '@/utils/mediaClient'
import {
	LESSON_VIDEO_TRACKING,
	type LessonVideoTracking,
} from '@/utils/lessonVideoTracking'
import { useCaptions } from '@/utils/mediaCaptions'
import { allowSkipUpTo, clampSkipTarget } from '@/utils/videoSkipGuard'

type PlayerStatus = 'loading' | 'ready' | 'error' | 'preview'

const props = defineProps<{
	/** Media Asset name (MA-YYYY-NNNNN) whose token-gated HLS to play. */
	asset: string
	/** Optional still shown before the first frame. */
	poster?: string
	/** Editor preview context: render a summary, never mint playback tokens. */
	preview?: boolean
}>()

const emit = defineEmits<{
	/** The playhead moved, in seconds. */
	time: [seconds: number]
	/** Playback was put back where this learner stopped last time. */
	resume: [seconds: number]
}>()

// The player never shows native controls: they allow download, frame-stepping
// past the seek bar and picture-in-picture, none of which protected content
// permits. Every transport below is ours.
const containerRef = ref<HTMLElement | null>(null)
const videoRef = ref<HTMLVideoElement | null>(null)

// Lesson.vue provides the watch tracker; standalone mounts (editor previews,
// other pages) have none and simply never report or resume.
const lessonTracking = inject<LessonVideoTracking | null>(
	LESSON_VIDEO_TRACKING,
	null
)

const status = ref<PlayerStatus>(props.preview ? 'preview' : 'loading')
const errorText = ref('')
const playing = ref(false)
const currentTime = ref(0)
const duration = ref(0)
const muted = ref(false)
const volume = ref(1)
const playbackRate = ref(1)

/* --- Watermark ------------------------------------------------------- */

const WATERMARK_OPACITY = 0.08
const WATERMARK_INTERVAL_MS = 30_000
// Five anchored spots: the four corners inset from the edges, plus the middle.
const WATERMARK_POSITIONS = [
	{ top: '6%', insetInlineStart: '4%' },
	{ top: '6%', insetInlineEnd: '4%' },
	{ top: '50%', left: '50%', transform: 'translate(-50%, -50%)' },
	{ bottom: '14%', insetInlineStart: '4%' },
	{ bottom: '14%', insetInlineEnd: '4%' },
] as const

// A seeded generator (mulberry32) drives the drift so the sequence is stable
// within a session but seeded per page load — a viewer cannot predict where
// the mark sits next, and never sees it linger on one anchor.
const seed = (Date.now() ^ Math.floor(Math.random() * 0xffffffff)) >>> 0
const nextRandom = (() => {
	let state = seed
	return () => {
		state = (state + 0x6d2b79f5) | 0
		let mixed = Math.imul(state ^ (state >>> 15), 1 | state)
		mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed
		return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296
	}
})()

const watermarkPos = ref(0)
const nextWatermarkPos = (): number => {
	const next = Math.floor(nextRandom() * WATERMARK_POSITIONS.length)
	// Never dwell: if the roll lands on the current anchor, step forward.
	return next === watermarkPos.value
		? (next + 1) % WATERMARK_POSITIONS.length
		: next
}
let watermarkTimer: ReturnType<typeof setInterval> | null = null

// main.js provides $user app-wide and mountBlock provides it inside EditorJS
// blocks; both hold the resource with full_name/email. Anonymous preview
// viewers get an honest "Guest" mark.
const userResource = inject<{
	data: { full_name?: string; email?: string } | null
} | null>('$user', null)
const watermarkText = computed(() => {
	const data = userResource?.data
	if (data?.full_name || data?.email) {
		return [data.full_name, data.email].filter(Boolean).join(' · ')
	}
	return __('Guest')
})

/* --- Playback speed cap ---------------------------------------------- */

const SPEED_MIN = 0.75
const SPEED_MAX = 2
const SPEED_OPTIONS = [0.75, 1, 1.25, 1.5, 1.75, 2]

const setSpeed = (rate: number | string): void => {
	const requested = Number(rate)
	const clamped = Math.min(
		SPEED_MAX,
		Math.max(SPEED_MIN, Number.isFinite(requested) ? requested : 1)
	)
	playbackRate.value = clamped
	if (videoRef.value) videoRef.value.playbackRate = clamped
}

/* --- Token minting and hls.js attachment ----------------------------- */

// Tokens live 300 s, so a stream outlives them: on an auth failure the player
// re-mints the playlist once and resumes where it stopped; a second failure
// surfaces an error instead of looping.
const MAX_REMINT_ATTEMPTS = 1
let HlsCtor: any = null
let hlsInstance: any = null
let playlistUrl: string | null = null
let remintAttempts = 0
let mediaRecoveryTried = false
let minting = false
// Set while an hls.js attach awaits MANIFEST_PARSED, cleared on settle: the
// reject path for that await. Without it a fatal error before the first
// parse (e.g. Chromium without H.264: manifestIncompatibleCodecsError)
// leaves the promise — and with it `minting` — pending forever, dead-ending
// the Try-again button. Same settle-once shape as the native path's
// onAttachError below.
let pendingAttachReject: ((error: unknown) => void) | null = null
// Set at unmount: an in-flight mint must abort instead of attaching a fresh
// source to the dead component — the hls instance that would build against
// the detached video is never destroyed.
let disposed = false

const showErrorState = (message: string): void => {
	errorText.value = message
	status.value = 'error'
}

// Safari's native HLS exposes no HTTP status for its playlist and segment
// fetches: the page only ever sees the video's error event. On this
// token-gated source an expired token is the dominant failure, so the
// rejection carries the same remint-eligible marker a refused mint fetch
// sets, and the once-only re-mint budget in mintAndAttach applies unchanged.
const nativeHlsError = (): Error & { status?: number } => {
	const error: Error & { status?: number } = new Error(
		`native HLS playback failed (code ${
			videoRef.value?.error?.code ?? 'unknown'
		})`
	)
	error.status = 403
	return error
}

/* --- Resume at the stored pause point ---------------------------------- */

// Applied once per asset: on the first manifest parse (hls.js) or
// loadedmetadata (native HLS) after the asset changed. Re-mints keep the
// playing position through their own resume path above.
let resumeApplied = false

const seekToResume = (): void => {
	if (resumeApplied) return
	resumeApplied = true
	const video = videoRef.value
	if (!lessonTracking || !video) return
	const position = lessonTracking.resumeFor(props.asset)
	if (!(position > 0)) return
	emit('resume', position)
	// Seed the skip guard with the furthest watched point BEFORE seeking, so
	// the automatic resume is never read as a skip and snapped back.
	allowSkipUpTo(video, lessonTracking.watchedFor(props.asset))
	video.currentTime = clampSkipTarget(video, position)
}

/* --- Captions --------------------------------------------------------- */

// The listing rides the same gated API as the playlist and starts captions
// off; a refused or empty listing simply renders no CC button anywhere.
// Previews never mint tokens, so they never list captions either.
const {
	tracks: captionTracks,
	active: activeCaption,
	select: selectCaption,
	load: loadCaptions,
	refresh: refreshCaptions,
} = useCaptions(computed(() => props.asset))

// One track element, the active language only — its :key re-creates the
// element when the language switches, so the browser re-fetches the gated
// URL of that language instead of reusing the old track's response.
const activeCaptionTrack = computed(() =>
	captionTracks.value.find(
		(track) => track.language_code === activeCaption.value
	)
)

const captionMenuOpen = ref(false)
const ccRef = ref<HTMLElement | null>(null)

const toggleCaptionMenu = (): void => {
	captionMenuOpen.value = !captionMenuOpen.value
	// A listing minted when the video loaded dies with its 300 s token, so
	// every open re-fetches before the learner picks. A failed refresh
	// keeps the last-known entries and the button — stale URLs beat no
	// menu.
	if (captionMenuOpen.value) void refreshCaptions()
}

const chooseCaption = (lang: string | null): void => {
	selectCaption(lang)
	captionMenuOpen.value = false
}

// The menu is popover-styled, so a pointer outside it reads as "not this" —
// close without disturbing the selection. Registered for the component's
// life; it only ever acts while the menu is open.
const onDocumentPointerDown = (event: Event): void => {
	if (!captionMenuOpen.value) return
	const target = event.target as Node | null
	if (!target || ccRef.value?.contains(target)) return
	captionMenuOpen.value = false
}

const attachSource = async (url: string, resume: boolean): Promise<void> => {
	const video = videoRef.value
	if (!video) return
	if (!HlsCtor) {
		// Loaded only when the player actually mounts, so pages without
		// protected video never pay for the library.
		;({ default: HlsCtor } = await import('hls.js'))
	}
	if (disposed) return

	if (HlsCtor.isSupported()) {
		if (!hlsInstance) {
			hlsInstance = new HlsCtor()
			hlsInstance.attachMedia(video)
			hlsInstance.on(HlsCtor.Events.ERROR, onHlsError)
		} else {
			hlsInstance.stopLoad()
		}
		const resumeAt = resume ? video.currentTime : 0
		const wasPlaying = resume && !video.paused && !video.ended
		await new Promise<void>((resolve, reject) => {
			let settled = false
			// Whichever of parse or fatal error happens first wins; the other
			// no-ops (a `once` handler from a settled attach can still fire on
			// a later re-mint's loadSource).
			const settle = () => {
				settled = true
				pendingAttachReject = null
			}
			pendingAttachReject = (error) => {
				if (settled) return
				settle()
				reject(error)
			}
			hlsInstance.once(HlsCtor.Events.MANIFEST_PARSED, () => {
				if (settled) return
				settle()
				if (resumeAt > 0) video.currentTime = resumeAt
				seekToResume()
				if (wasPlaying) video.play()?.catch(() => {})
				resolve()
			})
			hlsInstance.loadSource(url)
		})
	} else if (video.canPlayType(HLS_MIME)) {
		// Safari's native HLS plays the blobbed master directly; its URIs are
		// absolute by the time they get here.
		const resumeAt = resume ? video.currentTime : 0
		const wasPlaying = resume && !video.paused && !video.ended
		await new Promise<void>((resolve, reject) => {
			const settle = () => {
				video.removeEventListener('loadedmetadata', onMetadata)
				video.removeEventListener('error', onAttachError)
			}
			const onMetadata = () => {
				settle()
				if (resumeAt > 0) video.currentTime = resumeAt
				seekToResume()
				if (wasPlaying) video.play()?.catch(() => {})
				resolve()
			}
			// A refused segment (expired token) surfaces only as this event;
			// without a rejection the awaited promise — and with it `minting`
			// — would never settle and the failure would go unhandled.
			const onAttachError = () => {
				settle()
				reject(nativeHlsError())
			}
			video.addEventListener('loadedmetadata', onMetadata)
			video.addEventListener('error', onAttachError)
			video.src = url
			video.load()
		})
	} else {
		throw new Error('no HLS support')
	}

	if (playlistUrl) URL.revokeObjectURL(playlistUrl)
	playlistUrl = url
}

const onHlsError = (_event: unknown, data: any): void => {
	if (!data?.fatal || !hlsInstance) return
	// A fatal error while an attach is still settling settles that attach
	// instead of running recovery: its rejection reaches mintAndAttach's
	// catch, which owns the remint budget and the error state — so `minting`
	// can never stay held. The status rides along so a refused fetch stays
	// remint-eligible, exactly like the native path's onAttachError.
	if (pendingAttachReject) {
		const error: Error & { status?: number } = new Error(
			`hls.js fatal error before manifest parsed (${data.details ?? data.type})`
		)
		error.status = data.response?.code
		pendingAttachReject(error)
		return
	}
	const code = data.response?.code
	if (
		data.type === HlsCtor.ErrorTypes.NETWORK_ERROR &&
		(code === 401 || code === 403)
	) {
		if (remintAttempts < MAX_REMINT_ATTEMPTS) {
			remintAttempts += 1
			void mintAndAttach({ resume: true })
		} else {
			showErrorState(errorTextFor({ status: code }))
		}
	} else if (
		data.type === HlsCtor.ErrorTypes.MEDIA_ERROR &&
		!mediaRecoveryTried
	) {
		// The one standard hls.js media-error recovery attempt.
		mediaRecoveryTried = true
		hlsInstance.recoverMediaError()
	} else {
		showErrorState(errorTextFor(data))
	}
}

// Mid-playback failures of the native engine get the same once-only re-mint
// onHlsError gives the hls.js path. Only the native engine reports through
// the video element — when hls.js owns the media it errors via onHlsError —
// and errors arriving while a mint/attach is still settling are routed by
// that flow's own rejection instead, so both guards.
const onVideoError = (): void => {
	if (hlsInstance || minting) return
	if (remintAttempts < MAX_REMINT_ATTEMPTS) {
		remintAttempts += 1
		void mintAndAttach({ resume: true })
	} else {
		showErrorState(errorTextFor(videoRef.value?.error ?? new Error()))
	}
}

const mintAndAttach = async ({ resume = false } = {}): Promise<void> => {
	if (minting || !props.asset) return
	minting = true
	try {
		const text = await fetchMediaPlaylist(props.asset, {
			// Re-mints must bypass any cached copy of the identical URL.
			bust: resume ? `${Date.now()}` : '',
		})
		// Unmounted while the mint was in flight: nothing left to attach to.
		if (disposed) return
		await attachSource(playlistObjectUrl(text), resume)
		remintAttempts = 0
		mediaRecoveryTried = false
		status.value = 'ready'
	} catch (error) {
		if (isAuthFailure(error) && remintAttempts < MAX_REMINT_ATTEMPTS) {
			remintAttempts += 1
			minting = false
			return mintAndAttach({ resume: true })
		}
		showErrorState(errorTextFor(error))
	} finally {
		minting = false
	}
}

const retry = (): void => {
	remintAttempts = 0
	mediaRecoveryTried = false
	errorText.value = ''
	status.value = 'loading'
	void mintAndAttach()
}

watch(
	() => props.asset,
	(asset) => {
		if (!asset || props.preview) return
		remintAttempts = 0
		mediaRecoveryTried = false
		// A different video: its resume and reporting budget start fresh.
		resumeApplied = false
		lastReportAt = 0
		errorText.value = ''
		status.value = 'loading'
		void mintAndAttach()
		// Captions belong to the outgoing video: close the menu, drop its
		// tracks, and load the new asset's list (which starts captions off).
		captionMenuOpen.value = false
		captionTracks.value = []
		void loadCaptions()
	}
)

/* --- Transport -------------------------------------------------------- */

const togglePlay = (): void => {
	const video = videoRef.value
	if (!video) return
	if (video.paused) video.play()?.catch(() => {})
	else video.pause()
}

const syncTime = (): void => {
	currentTime.value = videoRef.value?.currentTime ?? 0
	emit('time', currentTime.value)
	reportProgress()
}

/* --- Watch-progress reporting ----------------------------------------- */

// Lesson.vue listens for these reports to build its tracking payload; the
// throttle keeps a playing video from reporting on every timeupdate, while a
// pause or an end always lands a final position.
const REPORT_THROTTLE_MS = 5_000
let lastReportAt = 0

const reportProgress = (force = false): void => {
	const video = videoRef.value
	if (!lessonTracking || !video) return
	// Nothing before the first attach has played: a load-time timeupdate
	// still sits at 0, and reporting it would write the stored pause point
	// back to the start under last-write-wins.
	if (!resumeApplied) return
	const now = Date.now()
	if (!force && now - lastReportAt < REPORT_THROTTLE_MS) return
	lastReportAt = now
	lessonTracking.report(props.asset, video.currentTime, video.duration)
}

const onPause = (): void => {
	playing.value = false
	reportProgress(true)
}

const onEnded = (): void => {
	playing.value = false
	reportProgress(true)
}

const syncDuration = (): void => {
	if (videoRef.value?.duration && Number.isFinite(videoRef.value.duration)) {
		duration.value = videoRef.value.duration
	}
}

const seekTo = (value: string): void => {
	const video = videoRef.value
	if (!video) return
	video.currentTime = Number(value)
	currentTime.value = video.currentTime
}

const toggleMute = (): void => {
	const video = videoRef.value
	if (!video) return
	video.muted = !video.muted
	muted.value = video.muted
}

const setVolumeFromInput = (value: string): void => {
	const video = videoRef.value
	if (!video) return
	const next = Math.min(1, Math.max(0, Number(value)))
	volume.value = next
	video.volume = next
	if (next > 0 && video.muted) {
		video.muted = false
		muted.value = false
	}
}

const toggleFullscreen = (): void => {
	if (document.fullscreenElement) document.exitFullscreen()
	else containerRef.value?.requestFullscreen()
}

/* --- Lifecycle -------------------------------------------------------- */

onMounted(() => {
	document.addEventListener('pointerdown', onDocumentPointerDown)
	watermarkTimer = setInterval(() => {
		watermarkPos.value = nextWatermarkPos()
	}, WATERMARK_INTERVAL_MS)
	setSpeed(1)
	if (!props.preview && props.asset) {
		void mintAndAttach()
		void loadCaptions()
	}
})

onBeforeUnmount(() => {
	document.removeEventListener('pointerdown', onDocumentPointerDown)
	disposed = true
	// The hls instance being destroyed below will never fire MANIFEST_PARSED,
	// so an attach still settling must be released here rather than leak.
	pendingAttachReject?.(new Error('player unmounted'))
	if (watermarkTimer) clearInterval(watermarkTimer)
	hlsInstance?.destroy()
	hlsInstance = null
	if (playlistUrl) URL.revokeObjectURL(playlistUrl)
	playlistUrl = null
})

defineExpose({
	setSpeed,
	playbackRate,
	status,
	// What the chapter list and timed quizzes around the player drive it with. A
	// jump goes through the element, so the no-skipping guard still applies.
	seek: (seconds: number) => seekTo(String(seconds)),
	play: () => videoRef.value?.play()?.catch(() => {}),
	pause: () => videoRef.value?.pause(),
})
</script>

<style scoped>
/* token-exempt-start: the transport sits on the video still, which is its own
   dark surface in either theme — the same reasoning as VideoBlock's slider. */
.duration-slider {
	-webkit-appearance: none;
	appearance: none;
	border-radius: 10px;
	background-color: theme('colors.gray.600');
	cursor: pointer;
}

.duration-slider::-webkit-slider-thumb {
	width: 2px;
	border-radius: 50%;
	-webkit-appearance: none;
	background-color: theme('colors.white');
}

@media screen and (-webkit-min-device-pixel-ratio: 0) {
	input[type='range'] {
		overflow: hidden;
		width: 100%;
		-webkit-appearance: none;
	}

	input[type='range']::-webkit-slider-thumb {
		-webkit-appearance: none;
		cursor: pointer;
		box-shadow: -500px 0 0 500px theme('colors.white');
	}
}
/* token-exempt-end */
</style>
