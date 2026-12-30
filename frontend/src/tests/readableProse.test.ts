// Long-form reading surfaces: rich-text wrappers should render body copy at
// 16px (prose-base) and cap paragraph measure at 70ch via lms-readable-prose,
// instead of the narrow prose-sm / full-width defaults.
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const SRC = join(__dirname, '..')

const PAGES: Array<[string, number]> = [
	['pages/Lesson.vue', 4],
	['components/InlineEdit/AboutSection.vue', 1],
	['pages/Batches/BatchOverview.vue', 1],
	['pages/ProfileAbout.vue', 1],
	['pages/JobDetail.vue', 1],
]

const richTextWrappers = (source: string) =>
	[...source.matchAll(/class="([^"]*ProseMirror[^"]*)"/g)].map((m) => m[1])

describe('readable long-form prose', () => {
	it.each(PAGES)(
		'%s uses prose-base + lms-readable-prose on its rich-text wrappers',
		(file, expected) => {
			const source = readFileSync(join(SRC, file), 'utf8')
			const wrappers = richTextWrappers(source)
			expect(wrappers).toHaveLength(expected)
			for (const cls of wrappers) {
				expect(cls).toContain('prose-base')
				expect(cls).toContain('lms-readable-prose')
				expect(cls).not.toMatch(/\bprose-sm\b/)
				// Reading typography must not drop the table styling.
				expect(cls).toContain('prose-table:table-fixed')
				expect(cls).toContain('max-w-none')
			}
		},
	)

	it('index.css caps paragraph measure at 70ch inside lms-readable-prose', () => {
		const css = readFileSync(join(SRC, 'index.css'), 'utf8')
		expect(css).toMatch(
			/\.lms-readable-prose\s+:where\(\s*p,\s*li,\s*blockquote\s*\)\s*\{\s*max-width:\s*70ch;?\s*\}/,
		)
	})

	it('CourseHeading gives short_introduction body leading and a readable measure', () => {
		const source = readFileSync(
			join(SRC, 'components/Courses/CourseHeading.vue'),
			'utf8',
		)
		const match = source.match(
			/<p[^>]*v-else-if="course\.short_introduction"[^>]*>/,
		)
		expect(match).not.toBeNull()
		const tag = match![0]
		expect(tag).toContain('text-ink-gray-7')
		expect(tag).toContain('text-base')
		expect(tag).toContain('leading-7')
		expect(tag).toContain('max-w-prose')
	})
})
