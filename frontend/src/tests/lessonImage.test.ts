import { describe, expect, it, vi } from 'vitest'
// @ts-expect-error @editorjs/simple-image ships no type declarations
import SimpleImage from '@editorjs/simple-image'
import LessonImage, {
	IMAGE_LINK,
	LESSON_PRIVATE_MEDIA_ENDPOINT,
	lessonImageDisplayUrl,
	lessonImageStoredUrl,
} from '@/utils/lessonImage'

vi.stubGlobal('__', (text: string) => text)

describe('pasted image links in a lesson', () => {
	it.each([
		'https://lms.b-cdn.net/hero.jpg',
		'https://lms.b-cdn.net/hero.webp?width=600',
		'https://imagedelivery.net/ZWd9g1K7eljCn_KDTu_MWA/083eb7b2-5392-4565-b69e-aff66acddd00/public',
		'https://school.example.com/cdn-cgi/imagedelivery/ZWd9g1K7eljCn_KDTu_MWA/083eb7b2/w=400,sharpen=3',
	])('turns %s into an image', (link) => {
		expect(IMAGE_LINK.test(link)).toBe(true)
	})

	it('leaves a page link as text', () => {
		expect(IMAGE_LINK.test('https://school.example.com/about')).toBe(false)
	})

	it('keeps the tags and files Simple Image already takes from a paste', () => {
		const config = LessonImage.pasteConfig
		expect(config.patterns.image).toBe(IMAGE_LINK)
		expect(config.tags).toBeTruthy()
	})
})

describe('the display address of a stored lesson image', () => {
	const PRIVATE = '/private/files/ccqs_m1_strength_gain.png'

	it('sends a private file to the gated endpoint, address percent-encoded', () => {
		expect(lessonImageDisplayUrl(PRIVATE)).toBe(
			LESSON_PRIVATE_MEDIA_ENDPOINT + encodeURIComponent(PRIVATE)
		)
	})

	it('rewrites a private address that carries an origin as its path', () => {
		expect(
			lessonImageDisplayUrl(
				'https://lms.concreteinfo.online/private/files/ccqs_x.png'
			)
		).toBe(
			LESSON_PRIVATE_MEDIA_ENDPOINT +
				encodeURIComponent('/private/files/ccqs_x.png')
		)
	})

	it.each([
		'/files/hero.jpg',
		'https://lms.b-cdn.net/hero.webp?width=600',
		'data:image/png;base64,iVBORw0KGgo=',
	])('leaves %s as it is', (url) => {
		expect(lessonImageDisplayUrl(url)).toBe(url)
	})

	it('matches the endpoint the backend rewrites private media to', () => {
		expect(LESSON_PRIVATE_MEDIA_ENDPOINT).toBe(
			'/api/method/lms.lms.doctype.course_lesson.course_lesson.serve_resource?file_url='
		)
	})
})

describe('the stored address behind a gated url', () => {
	it('decodes a gated url back to the private file', () => {
		const stored = '/private/files/ccqs_m1_strength_gain.png'
		expect(lessonImageStoredUrl(lessonImageDisplayUrl(stored))).toBe(stored)
	})

	it('decodes a gated url built from an origin address to its path', () => {
		const absolute =
			'https://lms.concreteinfo.online/private/files/ccqs_x.png'
		expect(lessonImageStoredUrl(lessonImageDisplayUrl(absolute))).toBe(
			'/private/files/ccqs_x.png'
		)
	})

	it.each([
		'/files/hero.jpg',
		'https://lms.b-cdn.net/hero.webp?width=600',
	])('leaves %s alone', (url) => {
		expect(lessonImageStoredUrl(url)).toBe(url)
	})
})

describe('the lesson image tool', () => {
	const PRIVATE = '/private/files/ccqs_m1_strength_gain.png'
	const GATED = LESSON_PRIVATE_MEDIA_ENDPOINT + encodeURIComponent(PRIVATE)

	const makeApi = () => ({
		blocks: { getCurrentBlockIndex: () => 0, stretchBlock: vi.fn() },
		styles: { block: 'cdx-block', loader: 'cdx-loader', input: 'cdx-input' },
		i18n: { t: (text: string) => text },
	})

	const makeTool = (data: Record<string, unknown> = {}) => {
		const api = makeApi()
		const tool = new LessonImage({ data, api, readOnly: false })
		const wrapper = tool.render()
		document.body.append(wrapper)
		return { tool, wrapper, api }
	}

	it('hands the base class the gated url, never the stored one', () => {
		const { tool } = makeTool({ url: PRIVATE, caption: 'Fig 1' })
		const image = tool.nodes.image
		expect(image.getAttribute('src')).toBe(GATED)
		// The caption and tunes ride along through the same translation.
		expect(tool.data.caption).toBe('Fig 1')
	})

	it('saves the stored url back', () => {
		const { tool, wrapper } = makeTool({ url: PRIVATE })
		// The image loaded, so the <img> the base reads back from is in the DOM.
		tool.nodes.image.dispatchEvent(new Event('load'))
		expect(tool.save(wrapper).url).toBe(PRIVATE)
	})

	it('saves an absolute private address back as its path', () => {
		const { tool, wrapper } = makeTool({
			url: 'https://lms.concreteinfo.online/private/files/ccqs_x.png',
		})
		tool.nodes.image.dispatchEvent(new Event('load'))
		expect(tool.save(wrapper).url).toBe('/private/files/ccqs_x.png')
	})

	it('saves a newly pasted image as itself', () => {
		const { tool, wrapper } = makeTool({ url: PRIVATE })
		tool.data = { url: 'https://lms.b-cdn.net/replacement.jpg' }
		expect(tool.save(wrapper).url).toBe('https://lms.b-cdn.net/replacement.jpg')
	})

	it('saves a replacement private address as itself, not the endpoint', () => {
		const { tool, wrapper } = makeTool({ url: PRIVATE })
		tool.data = { url: '/private/files/replaced_diagram.png' }
		tool.nodes.image.dispatchEvent(new Event('load'))
		expect(tool.save(wrapper).url).toBe('/private/files/replaced_diagram.png')
	})

	it('saves a replacement external address exactly as the base does', () => {
		const external = 'https://lms.b-cdn.net/replacement.jpg'
		const { tool, wrapper, api } = makeTool({ url: PRIVATE })
		tool.data = { url: external }
		tool.nodes.image.dispatchEvent(new Event('load'))

		// The same block on the unmodified base class, in the same state.
		const plain = new SimpleImage({
			data: { url: external },
			api,
			readOnly: false,
		})
		const plainWrapper = plain.render()
		plain.nodes.image.dispatchEvent(new Event('load'))

		expect(tool.save(wrapper)).toEqual(plain.save(plainWrapper))
	})

	it('keeps saving the stored address over repeated saves', () => {
		const { tool, wrapper } = makeTool({ url: PRIVATE })
		tool.nodes.image.dispatchEvent(new Event('load'))
		expect(tool.save(wrapper).url).toBe(PRIVATE)
		expect(tool.save(wrapper).url).toBe(PRIVATE)
	})

	it('behaves as before on a block that never had a stored url', () => {
		const { tool, wrapper } = makeTool({})
		tool.data = { url: 'https://lms.b-cdn.net/first.jpg' }
		expect(tool.save(wrapper).url).toBe('https://lms.b-cdn.net/first.jpg')
	})

	it('stops the loader and says the image failed', () => {
		vi.spyOn(console, 'log').mockImplementation(() => {})
		const { tool, wrapper } = makeTool({ url: PRIVATE })
		tool.nodes.image.dispatchEvent(new Event('error'))
		expect(wrapper.querySelector('.cdx-loader')).toBeNull()
		expect(wrapper.textContent).toContain('This image could not be loaded.')
		// A failure changes nothing in the data, so the lesson still stores the
		// private address.
		expect(tool.save(wrapper).url).toBe(PRIVATE)
	})

	it('drops the failure note when a replaced image loads', () => {
		vi.spyOn(console, 'log').mockImplementation(() => {})
		const { tool, wrapper } = makeTool({ url: PRIVATE })
		tool.nodes.image.dispatchEvent(new Event('error'))
		tool.data = { url: 'https://lms.b-cdn.net/replacement.jpg' }
		tool.nodes.image.dispatchEvent(new Event('load'))
		expect(wrapper.textContent).not.toContain(
			'This image could not be loaded.'
		)
	})
})
