import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import NarrationBlock from '@/components/NarrationBlock.vue'
import { Narration } from '@/utils/narrationBlock'
import { startRecording } from '@/utils/recorder'

const { upload } = vi.hoisted(() => ({ upload: vi.fn() }))
vi.mock('@/utils/chunkedUpload', () => ({ uploadFile: upload }))
vi.mock('@/utils/blockMount', () => ({ mountBlock: vi.fn() }))

const stopTrack = vi.fn()

class FakeRecorder extends EventTarget {
	static supported = 'audio/webm;codecs=opus'
	static isTypeSupported = (mime: string) => mime === FakeRecorder.supported
	state = 'inactive'
	start() {
		this.state = 'recording'
	}
	stop() {
		this.state = 'inactive'
		const data = new Event('dataavailable') as Event & { data: Blob }
		data.data = new Blob(['sound'])
		this.dispatchEvent(data)
		this.dispatchEvent(new Event('stop'))
	}
}

const microphone = (answer: () => Promise<unknown>) => {
	Object.assign(window, { MediaRecorder: FakeRecorder })
	Object.defineProperty(navigator, 'mediaDevices', {
		value: { getUserMedia: answer },
		configurable: true,
	})
}
const allowed = () =>
	microphone(async () => ({ getTracks: () => [{ stop: stopTrack }] }))

afterEach(() => {
	delete (window as unknown as { MediaRecorder?: unknown }).MediaRecorder
	upload.mockReset()
	stopTrack.mockReset()
})

const button = (root: HTMLElement) => root.querySelector('button')!
const status = (root: HTMLElement) =>
	root.querySelector('[role="status"]')!.textContent

describe('recording', () => {
	it('names a take so the lesson player can play it, and frees the microphone', async () => {
		allowed()
		const recording = await startRecording(new Date('2026-12-30T10:20:30Z'))
		const file = await recording.stop()
		expect(file.name).toBe('narration-20261230102030.weba')
		expect(file.type).toBe('audio/webm')
		expect(stopTrack).toHaveBeenCalled()
	})

	it('records, uploads to the lesson and saves the address', async () => {
		allowed()
		URL.createObjectURL = () => 'blob:take'
		URL.revokeObjectURL = () => {}
		upload.mockResolvedValue({ file_url: '/private/files/narration.weba' })
		const tool = new Narration({
			readOnly: false,
			config: { docname: 'LESSON-1' },
		})
		const root = tool.render()
		expect(button(root).textContent).toBe('Start recording')

		button(root).click()
		await flushPromises()
		expect(button(root).textContent).toBe('Stop recording')
		button(root).click()
		await flushPromises()

		expect(upload.mock.calls[0][1]).toEqual({
			doctype: 'Course Lesson',
			docname: 'LESSON-1',
			fieldname: 'content',
		})
		expect(tool.save()).toEqual({ file_url: '/private/files/narration.weba' })
		expect(root.querySelector('audio')!.getAttribute('src')).toBe('blob:take')
		expect(status(root)).toBe('Recording saved.')
		expect(button(root).textContent).toBe('Record again')
		tool.destroy()
	})

	it('says what to do when the microphone is refused', async () => {
		microphone(async () => {
			throw Object.assign(new Error('denied'), { name: 'NotAllowedError' })
		})
		const root = new Narration({ readOnly: false }).render()
		button(root).click()
		await flushPromises()
		expect(status(root)).toBe('Allow microphone access to record.')
		expect(button(root).disabled).toBe(false)
	})

	it('disables recording where the browser cannot', () => {
		const root = new Narration({ readOnly: false }).render()
		expect(button(root).disabled).toBe(true)
	})

	it('releases the microphone when the block is deleted mid-take', async () => {
		allowed()
		const tool = new Narration({ readOnly: false })
		const root = tool.render()
		button(root).click()
		await flushPromises()
		tool.destroy()
		expect(stopTrack).toHaveBeenCalled()
		expect(upload).not.toHaveBeenCalled()
	})

	it('needs a recording to be kept', () => {
		const tool = new Narration({ readOnly: false })
		expect(tool.validate({ title: 'x' })).toBe(false)
		expect(tool.validate({ file_url: '/private/files/a.m4a' })).toBe(true)
	})

	it('shows learners the title and a transcript', () => {
		const wrapper = mount(NarrationBlock, {
			props: {
				fileUrl: '/files/a.m4a',
				title: 'Curing',
				transcript: 'Keep it wet.',
			},
			global: { mocks: { __: (window as unknown as { __: unknown }).__ } },
		})
		expect(wrapper.text()).toContain('Curing')
		expect(wrapper.get('details').text()).toContain('Keep it wet.')
		expect(wrapper.find('audio').exists()).toBe(true)
	})
})
