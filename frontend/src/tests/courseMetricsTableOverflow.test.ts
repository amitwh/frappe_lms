import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

// The last header holds an sr-only label, which is absolutely positioned. Unless the
// scroll box is its containing block it escapes the clipping and widens the page on a
// phone. jsdom does no layout, so the class is what can be checked.
describe('CourseMetricsTable', () => {
	it('contains its absolutely positioned label inside the scroll box', () => {
		const source = readFileSync(
			resolve(__dirname, '../components/Analytics/CourseMetricsTable.vue'),
			'utf8'
		)
		const box = source.match(/<div class="([^"]*overflow-x-auto[^"]*)"/)
		expect(box?.[1].split(' ')).toContain('relative')
	})
})
