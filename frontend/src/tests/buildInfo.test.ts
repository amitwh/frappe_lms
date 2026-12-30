// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { buildLabel, isStale } from '@/utils/buildInfo'
import { buildInfo } from '../../buildInfo'
import { resolve } from 'node:path'

describe('the build stamp', () => {
	it('reads the version and commit of the checkout', () => {
		const info = buildInfo(
			resolve(__dirname, '../..'),
			new Date('2026-12-30T18:10:00Z'),
		)
		expect(info.version).toMatch(/^\d+\.\d+\.\d+/)
		expect(info.commit).toMatch(/^[0-9a-f]{7,}$/)
		expect(info.built_at).toBe('2026-12-30T18:10:00.000Z')
	})

	it('is written in Indian time', () => {
		expect(
			buildLabel({
				version: '16.9.0',
				commit: 'b0ebe4e74',
				built_at: '2026-12-30T18:10:00Z',
			}),
		).toBe('16.9.0 · b0ebe4e74 · 30/12/2026, 23:40')
		expect(buildLabel({ version: '16.9.0' })).toBe('16.9.0')
	})

	it('is stale only when the server serves another build', () => {
		const mine = { version: '1', built_at: 'a' }
		expect(isStale(mine, { version: '1', built_at: 'b' })).toBe(true)
		expect(isStale(mine, { version: '1', built_at: 'a' })).toBe(false)
		expect(isStale(mine, null)).toBe(false)
		expect(isStale({ version: 'dev' }, { version: '1', built_at: 'b' })).toBe(
			false,
		)
	})
})
