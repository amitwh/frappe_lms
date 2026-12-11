// @ts-expect-error @editorjs/simple-image ships no type declarations
import SimpleImage from '@editorjs/simple-image'

// A pasted image link: a file ending in an image extension, with or without a query
// (Bunny Optimizer adds ?width=), or a Cloudflare Images delivery link, which ends in
// a variant name instead of an extension.
export const IMAGE_LINK =
	/^https?:\/\/(?:\S+\.(?:gif|jpe?g|tiff|png|webp|avif)(?:[?#]\S*)?|imagedelivery\.net\/[\w-]+\/[\w-]+\/[\w=,.-]+|[\w.-]+\/cdn-cgi\/imagedelivery\/[\w-]+\/[\w-]+\/[\w=,.-]+)$/i

// The reader path rewrites a lesson's private files to this access-gated endpoint
// (LESSON_PRIVATE_MEDIA_ENDPOINT in lms/lms/utils.py, served by serve_resource).
// The editor loads raw stored content, so it does the same rewriting for its own
// <img>: /private/files/… is readable only by whoever uploaded the file.
export const LESSON_PRIVATE_MEDIA_ENDPOINT =
	'/api/method/lms.lms.doctype.course_lesson.course_lesson.serve_resource?file_url='

// The exact address rule rewrite_private_media matches: /private/files/ followed
// by a tail carrying no quote or backslash.
const PRIVATE_FILE_ADDRESS = /\/private\/files\/[^"'\\]+/

/** The address an <img> may load for a stored lesson image: a private file goes
 * through the gated endpoint, anything else loads as it is. */
export function lessonImageDisplayUrl(storedUrl: string): string {
	return PRIVATE_FILE_ADDRESS.test(storedUrl)
		? LESSON_PRIVATE_MEDIA_ENDPOINT + encodeURIComponent(storedUrl)
		: storedUrl
}

/** The inverse: the stored address behind a url this tool handed out. */
export function lessonImageStoredUrl(displayUrl: string): string {
	if (!displayUrl.startsWith(LESSON_PRIVATE_MEDIA_ENDPOINT)) return displayUrl
	try {
		return decodeURIComponent(
			displayUrl.slice(LESSON_PRIVATE_MEDIA_ENDPOINT.length)
		)
	} catch {
		return displayUrl
	}
}

type LessonImageData = {
	url: string
	caption?: string
	withBorder?: boolean
	withBackground?: boolean
	stretched?: boolean
}

/** Simple Image, recognising the image links lessons are given in practice. */
export default class LessonImage extends SimpleImage {
	static get pasteConfig() {
		return { ...super.pasteConfig, patterns: { image: IMAGE_LINK } }
	}

	// The internals the untyped base builds at runtime that this tool reaches
	// into.
	declare nodes: {
		wrapper: HTMLDivElement
		imageHolder: HTMLDivElement
		image: HTMLImageElement
		caption: HTMLDivElement
	}
	declare CSS: Record<string, string>

	// The url exactly as the lesson stores it, and the one the <img> may load.
	private storedUrl: string
	private displayUrl: string
	private loadFailureMessage: HTMLParagraphElement | null = null

	constructor(config: {
		data?: { url?: string; caption?: string }
	} & Record<string, unknown>) {
		const storedUrl =
			typeof config?.data?.url === 'string' ? config.data.url : ''
		super({
			...config,
			data: { ...config?.data, url: lessonImageDisplayUrl(storedUrl) },
		})
		this.storedUrl = storedUrl
		this.displayUrl = lessonImageDisplayUrl(storedUrl)
	}

	// The base must only ever see a display address: whatever lands here is
	// rewritten before it reaches the base setter, which is what feeds the <img>.
	set data(value: Partial<LessonImageData>) {
		if (value && typeof value.url === 'string') {
			value = { ...value, url: lessonImageDisplayUrl(value.url) }
		}
		super.data = value
	}

	get data(): LessonImageData {
		return super.data
	}

	render(): HTMLElement {
		const wrapper = super.render()
		const image = this.nodes.image
		if (!image) return wrapper
		image.addEventListener('load', () => this.clearLoadFailure())
		image.addEventListener('error', () => this.showLoadFailure())
		return wrapper
	}

	// The base copies the <img>'s current src into the data before this returns,
	// so compare beforehand: a pasted, dropped or re-typed url is no longer the
	// display address this block started with, and is saved as it is.
	save(block: HTMLElement) {
		const keptTheStoredImage = this.data.url === this.displayUrl
		const saved = super.save(block)
		if (!keptTheStoredImage || !this.storedUrl) return saved
		saved.url = this.storedUrl
		return saved
	}

	// The base leaves its loading state only in the <img>'s own load handler,
	// so a failed load would spin forever. Finish the loading state here and
	// say so where the image would have been.
	private showLoadFailure(): void {
		const wrapper = this.nodes.wrapper
		if (!wrapper) return
		wrapper.classList.remove(this.CSS.loading)
		const message = document.createElement('p')
		message.className = 'text-p-sm text-ink-gray-6'
		message.textContent = __('This image could not be loaded.')
		wrapper.replaceChildren(message)
		this.loadFailureMessage = message
	}

	private clearLoadFailure(): void {
		this.loadFailureMessage?.remove()
		this.loadFailureMessage = null
	}
}
