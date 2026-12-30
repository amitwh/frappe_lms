/** Microphone recording for lesson narration. */

export interface Recording {
	stop: () => Promise<File>
	/** Give up: release the microphone without producing a file. */
	cancel: () => void
}

// m4a first: it plays on every phone. The second of each pair is the name the
// lesson's audio player and upload allow-list know the format by.
const FORMATS: [mime: string, extension: string][] = [
	['audio/mp4;codecs=mp4a.40.2', 'm4a'],
	['audio/webm;codecs=opus', 'weba'],
	['audio/webm', 'weba'],
]

export const canRecord = (): boolean =>
	typeof MediaRecorder !== 'undefined' &&
	Boolean(navigator.mediaDevices?.getUserMedia)

const fileName = (extension: string, now: Date): string =>
	`narration-${now.toISOString().replace(/\D/g, '').slice(0, 14)}.${extension}`

export async function startRecording(now = new Date()): Promise<Recording> {
	const format = FORMATS.find(([mime]) => MediaRecorder.isTypeSupported(mime))
	if (!format) throw new Error(__('This browser cannot record audio.'))
	const [mimeType, extension] = format

	const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
	const release = () => stream.getTracks().forEach((track) => track.stop())
	let recorder: MediaRecorder
	try {
		recorder = new MediaRecorder(stream, {
			mimeType,
			// Speech: clear at this rate, and about 0.5 MB a minute.
			audioBitsPerSecond: 64000,
		})
	} catch (error) {
		release()
		throw error
	}
	const chunks: Blob[] = []
	recorder.addEventListener('dataavailable', (event) => {
		if (event.data.size) chunks.push(event.data)
	})
	recorder.start(1000)

	return {
		stop: () =>
			new Promise<File>((resolve) => {
				recorder.addEventListener('stop', () => {
					release()
					resolve(
						new File(chunks, fileName(extension, now), {
							type: mimeType.split(';')[0],
						}),
					)
				})
				recorder.stop()
			}),
		cancel: () => {
			if (recorder.state !== 'inactive') recorder.stop()
			release()
		},
	}
}
