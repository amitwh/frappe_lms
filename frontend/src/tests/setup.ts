import { vi } from 'vitest'
import { config } from '@vue/test-utils'
import { safeHtml, vExternal } from '../directives'

// Node >= 26 exposes Web Storage through an own accessor on globalThis that
// lazily requires the internal/webstorage core module. That require cannot
// resolve inside vitest's worker, so the getter evaluates to undefined, and
// vitest's jsdom environment copies that broken binding onto the test window,
// where it shadows jsdom's own working Storage (which stays unreachable —
// window, window.window and document.defaultView all resolve to the test
// global). Providing our own Storage keeps the suite green on every Node.
class MemoryStorage implements Storage {
	private store = new Map<string, string>()

	get length(): number {
		return this.store.size
	}

	key(index: number): string | null {
		return Array.from(this.store.keys())[index] ?? null
	}

	getItem(key: string): string | null {
		return this.store.has(key) ? (this.store.get(key) as string) : null
	}

	setItem(key: string, value: string): void {
		key = String(key)
		this.store.set(key, String(value))
		// Real Storage exposes every key as an own enumerable property, so
		// Object.keys(storage) lists the entries.
		Object.defineProperty(this, key, {
			value: String(value),
			writable: true,
			enumerable: true,
			configurable: true,
		})
	}

	removeItem(key: string): void {
		this.store.delete(key)
		delete (this as unknown as Record<string, unknown>)[key]
	}

	clear(): void {
		// Delete the exposed key properties from the map's own keys — the
		// instance's own properties also include the private `store` field.
		for (const key of [...this.store.keys()]) {
			delete (this as unknown as Record<string, unknown>)[key]
		}
		this.store.clear()
	}
}
// Tests patch storage behaviour through Storage.prototype (a quota error, for
// one), so the class the spies see must be the one our instances use.
Object.defineProperty(globalThis, 'Storage', {
	value: MemoryStorage,
	writable: true,
	configurable: true,
})
const storages: Partial<Record<'localStorage' | 'sessionStorage', Storage>> = {}
for (const storageKey of ['localStorage', 'sessionStorage'] as const) {
	storages[storageKey] = new MemoryStorage()
	Object.defineProperty(globalThis, storageKey, {
		get: () => storages[storageKey],
		configurable: true,
	})
}

// main.js registers these on the app, so a component that uses one renders
// wrong under a bare mount() and the failure looks like missing data rather
// than a missing directive. Registering them here keeps component tests
// rendering what the app renders.
config.global.directives = {
	...config.global.directives,
	'safe-html': safeHtml,
	external: vExternal,
}

// main.js puts `__` on window; without it a script-block translation dies on a
// bare ReferenceError. Mirrors translate(), including the contract that a
// message with {0} returns a { format } object rather than a string.
vi.stubGlobal('__', (message: string) => {
	if (!/{\d+}/.test(message)) return message
	return {
		format: (...args: unknown[]) =>
			message.replace(/{(\d+)}/g, (match, index) =>
				args[Number(index)] === undefined ? match : String(args[Number(index)])
			),
	}
})
