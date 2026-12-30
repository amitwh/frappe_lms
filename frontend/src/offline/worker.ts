/** Registering the offline worker (lms/offline/sw.js) and telling it who is here. */
import { getLmsBasePath } from '@/utils/basePath'

export const offlineSupported = (): boolean =>
	typeof navigator !== 'undefined' &&
	'serviceWorker' in navigator &&
	typeof caches !== 'undefined'

export async function registerOffline(user: string | null): Promise<void> {
	if (!offlineSupported()) return
	const container = navigator.serviceWorker
	// The worker the build used to register sat under /assets and controlled
	// nothing; take it off the devices that have it.
	for (const registration of await container.getRegistrations())
		if (registration.scope.includes('/assets/lms/'))
			await registration.unregister()
	await container.register('/lms-sw.js', { scope: `/${getLmsBasePath()}` })
	const registration = await container.ready
	// Saved lessons belong to one person; a change of user clears them.
	registration.active?.postMessage({ type: 'owner', user: user ?? 'Guest' })
}
