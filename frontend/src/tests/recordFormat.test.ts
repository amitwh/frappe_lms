import { describe, expect, it } from 'vitest'
import { formatDate, formatSpan } from '@/utils/recordFormat'

describe('training record formatting', () => {
	it('writes dates day first and survives a missing one', () => {
		expect(formatDate('2026-12-30')).toBe('30/12/2026')
		expect(formatDate(null)).toBe('–')
	})

	it('writes watched time in hours and minutes', () => {
		expect(formatSpan(7500)).toBe('2 h 5 min')
		expect(formatSpan(59)).toBe('1 min')
	})
})
