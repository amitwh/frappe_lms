import { createApp, type App } from 'vue'
import type { BlockAPI } from '@editorjs/editorjs'
import { MapPin } from 'lucide-vue-next'
import { toast } from 'frappe-ui'
import HotspotsBlock from '@/components/HotspotsBlock.vue'
import UploadPlugin from '@/components/UploadPlugin.vue'
import { registerDirectives } from '@/directives'
import { mountBlock } from '@/utils/blockMount'
import { formBox, formButton, formInput, toolboxIcon } from '@/utils/blockForm'
import { makeRichField } from '@/utils/richField'
import { lessonImageDisplayUrl } from '@/utils/lessonImage'
import { safeUrl } from '@/utils/safeUrl'
import {
	clampPercent,
	normalizeSpots,
	type Hotspot,
} from '@/utils/hotspotsData'
import translationPlugin from '../translation'

type HotspotsData = { file_url?: string; alt?: string; spots?: Hotspot[] }

const IMAGE_FILE = /\.(png|jpe?g|gif|webp|avif|svg)$/i

/** An image with numbered points the learner opens one by one. */
export class Hotspots {
	private fileUrl: string
	// Uploaded in this sitting, so no saved lesson mentions it yet and the gated
	// endpoint would refuse it; its uploader can read the plain address.
	private isFresh = false
	private alt: string
	private spots: Hotspot[]
	private readonly readOnly: boolean
	private readonly block?: BlockAPI
	private readonly config: Record<string, unknown>
	private app: App | null = null
	private uploader: App | null = null
	private canvas: HTMLDivElement | null = null
	private list: HTMLDivElement | null = null

	constructor({
		data,
		readOnly,
		block,
		config,
	}: {
		data?: HotspotsData
		readOnly: boolean
		block?: BlockAPI
		config?: Record<string, unknown>
	}) {
		this.fileUrl = typeof data?.file_url === 'string' ? data.file_url : ''
		this.alt = typeof data?.alt === 'string' ? data.alt : ''
		this.spots = normalizeSpots(data?.spots)
		this.readOnly = readOnly
		this.block = block
		this.config = config ?? {}
	}

	static get toolbox() {
		return { title: __('Image hotspots'), icon: toolboxIcon(MapPin) }
	}

	static get isReadOnlySupported() {
		return true
	}

	render(): HTMLDivElement {
		const wrapper = document.createElement('div')
		if (this.readOnly) {
			// The reader's content already carries the access-checked address.
			this.app = mountBlock(wrapper, HotspotsBlock, {
				fileUrl: this.fileUrl,
				alt: this.alt,
				spots: this.spots,
			})
			return wrapper
		}

		const box = formBox()
		const picker = document.createElement('div')
		this.uploader = createApp(UploadPlugin, {
			uploadContext: this.config,
			onFileUploaded: (file: { file_url: string }) => this.setImage(file),
		})
		registerDirectives(this.uploader)
		this.uploader.use(translationPlugin)
		this.uploader.mount(picker)

		this.canvas = document.createElement('div')
		this.list = document.createElement('div')
		this.list.className = 'flex flex-col gap-3'

		box.append(
			picker,
			formInput(__('Image description'), this.alt, (value) => {
				this.alt = value.trim()
				this.block?.dispatchChange()
			}),
			this.canvas,
			this.list,
			formButton(__('Add point'), () => this.addSpot(50, 50)),
		)
		wrapper.append(box)
		this.drawImage()
		this.drawList()
		return wrapper
	}

	private setImage(file: { file_url: string }): void {
		if (!IMAGE_FILE.test(file.file_url)) {
			toast.error(__('Upload an image file for hotspots.'))
			return
		}
		this.fileUrl = file.file_url
		this.isFresh = true
		this.block?.dispatchChange()
		this.drawImage()
	}

	private addSpot(x: number, y: number): void {
		this.spots.push({ x: clampPercent(x), y: clampPercent(y), label: '' })
		this.block?.dispatchChange()
		this.drawMarkers()
		this.drawList()
	}

	private drawImage(): void {
		if (!this.canvas) return
		this.canvas.textContent = ''
		if (!this.fileUrl) return
		const hint = document.createElement('p')
		hint.className = 'mt-2 text-p-sm text-ink-gray-6'
		hint.textContent = __('Click the image to add a point.')

		const stage = document.createElement('div')
		stage.className = 'relative mt-1 inline-block max-w-full cursor-crosshair'
		stage.dataset.testid = 'hotspot-stage'
		const image = document.createElement('img')
		image.src = this.isFresh
			? safeUrl(this.fileUrl) || ''
			: lessonImageDisplayUrl(this.fileUrl)
		image.alt = this.alt
		image.className = 'block max-w-full rounded-6'
		stage.append(image)
		stage.addEventListener('click', (event) => {
			const rect = stage.getBoundingClientRect()
			if (!rect.width || !rect.height) return
			this.addSpot(
				((event.clientX - rect.left) / rect.width) * 100,
				((event.clientY - rect.top) / rect.height) * 100,
			)
		})
		this.canvas.append(hint, stage)
		this.drawMarkers()
	}

	private drawMarkers(): void {
		const stage = this.canvas?.querySelector('[data-testid="hotspot-stage"]')
		if (!stage) return
		stage.querySelectorAll('[data-marker]').forEach((el) => el.remove())
		this.spots.forEach((spot, index) => {
			const marker = document.createElement('span')
			marker.dataset.marker = ''
			marker.className =
				'pointer-events-none absolute grid size-7 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border-2 border-outline-gray-1 bg-surface-blue-7 text-p-sm font-semibold text-ink-base'
			marker.style.left = `${spot.x}%`
			marker.style.top = `${spot.y}%`
			marker.textContent = String(index + 1)
			stage.append(marker)
		})
	}

	private drawList(): void {
		if (!this.list) return
		this.list.textContent = ''
		this.spots.forEach((spot, index) => {
			const row = document.createElement('div')
			row.className = 'mt-2 rounded-6 border border-outline-gray-2 p-2'
			row.dataset.testid = 'hotspot-form'
			const heading = document.createElement('p')
			heading.className = 'text-p-sm font-semibold text-ink-gray-8'
			heading.textContent = __('Point {0}').format(index + 1)

			const position = document.createElement('div')
			position.className = 'flex gap-2'
			const axis = (key: 'x' | 'y', label: string) =>
				formInput(
					label,
					String(spot[key]),
					(value) => {
						spot[key] = clampPercent(value)
						this.block?.dispatchChange()
						this.drawMarkers()
					},
					'number',
				)
			position.append(axis('x', __('From left %')), axis('y', __('From top %')))

			row.append(
				heading,
				formInput(__('Title'), spot.label, (value) => {
					spot.label = value
					this.block?.dispatchChange()
				}),
				makeRichField({
					label: __('Explanation'),
					value: spot.text,
					onInput: (value) => {
						spot.text = value || undefined
						this.block?.dispatchChange()
					},
				}),
				position,
				formButton(__('Remove point'), () => {
					this.spots.splice(this.spots.indexOf(spot), 1)
					this.block?.dispatchChange()
					this.drawMarkers()
					this.drawList()
				}),
			)
			this.list!.append(row)
		})
	}

	destroy(): void {
		this.app?.unmount()
		this.uploader?.unmount()
		this.app = null
		this.uploader = null
	}

	validate(saved: HotspotsData): boolean {
		return Boolean(saved?.file_url)
	}

	save(): HotspotsData {
		return {
			...(this.fileUrl ? { file_url: this.fileUrl } : {}),
			...(this.alt ? { alt: this.alt } : {}),
			spots: normalizeSpots(this.spots),
		}
	}
}
