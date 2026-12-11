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
// by a tail carrying no quote or backslash, wherever it sits in the address.
const PRIVATE_FILE_ADDRESS = /\/private\/files\/[^"'\\]+/

/** The address an <img> may load for a stored lesson image: a private file goes
 * through the gated endpoint as its path (an origin in front is not part of the
 * file address), anything else loads as it is. */
export function lessonImageDisplayUrl(storedUrl: string): string {
	const match = storedUrl.match(PRIVATE_FILE_ADDRESS)
	if (!match) return storedUrl
	return LESSON_PRIVATE_MEDIA_ENDPOINT + encodeURIComponent(match[0])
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

	// The address the lesson keeps for the image this block currently shows
	// (the private path when one is being shown through the endpoint), and the
	// address the <img> may load. Recorded by the data setter, so they follow
	// the block when its image is replaced.
	declare private storedUrl: string
	declare private displayUrl: string
	private loadFailureMessage: HTMLParagraphElement | null = null

	constructor(config: {
		data?: { url?: string; caption?: string }
	} & Record<string, unknown>) {
		const storedUrl =
			typeof config?.data?.url === 'string' ? config.data.url : ''
		// Handing the display address through data lets the setter record the
		// pair, so the constructor needs no bookkeeping of its own.
		super({
			...config,
			data: { ...config?.data, url: lessonImageDisplayUrl(storedUrl) },
		})
	}

	// The base must only ever see a display address: whatever lands here is
	// rewritten before it reaches the base setter, which is what feeds the <img>.
	// The pair is recorded here as well, so save() knows which address the
	// lesson keeps for the image the block shows now. A value without a url —
	// a caption-only update — changes neither.
	set data(value: Partial<LessonImageData>) {
		if (value && typeof value.url === 'string') {
			this.displayUrl = lessonImageDisplayUrl(value.url)
			this.storedUrl = lessonImageStoredUrl(this.displayUrl)
			value = { ...value, url: this.displayUrl }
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
	// so compare beforehand. A private address still shown through the endpoint
	// (the image was not replaced) is saved as the address the lesson keeps;
	// anything else — public, external, a data: url, or a replaced image — is
	// saved exactly as the base produced it.
	save(block: HTMLElement) {
		const rewritten = this.storedUrl !== this.displayUrl
		const unchanged =
			this.data.url === this.displayUrl ||
			// After a previous save the data holds the stored address itself.
			this.data.url === this.storedUrl
		const saved = super.save(block)
		if (!rewritten || !unchanged || !this.storedUrl) return saved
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
