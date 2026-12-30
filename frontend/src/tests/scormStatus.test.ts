import { describe, expect, it } from 'vitest'
import { isScormComplete } from '@/utils/scormStatus'

describe('finishing a SCORM package', () => {
	it('accepts a 1.2 pass or completion', () => {
		for (const value of ['passed', 'completed'])
			expect(isScormComplete({ 'cmi.core.lesson_status': value })).toBe(true)
		for (const value of ['failed', 'incomplete', 'browsed'])
			expect(isScormComplete({ 'cmi.core.lesson_status': value })).toBe(false)
	})

	it('accepts a 2004 completion or pass, and never a fail', () => {
		expect(isScormComplete({ 'cmi.completion_status': 'completed' })).toBe(true)
		expect(isScormComplete({ 'cmi.success_status': 'passed' })).toBe(true)
		expect(
			isScormComplete({
				'cmi.completion_status': 'completed',
				'cmi.success_status': 'failed',
			}),
		).toBe(false)
		expect(isScormComplete({ 'cmi.completion_status': 'incomplete' })).toBe(
			false,
		)
		expect(isScormComplete({})).toBe(false)
	})
})
