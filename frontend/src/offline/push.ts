/** Asking this device to receive the app's notifications, and stopping. */
import { call } from 'frappe-ui'
import { offlineSupported } from '@/offline/worker'

export const pushSupported = (): boolean =>
	offlineSupported() && 'PushManager' in window && 'Notification' in window

const bytes = (base64url: string): Uint8Array => {
	const padded = base64url.replace(/-/g, '+').replace(/_/g, '/')
	const raw = atob(padded + '='.repeat((4 - (padded.length % 4)) % 4))
	return Uint8Array.from(raw, (char) => char.charCodeAt(0))
}

const manager = async () => (await navigator.serviceWorker.ready).pushManager

export async function currentSubscription(): Promise<PushSubscription | null> {
	return pushSupported() ? (await manager()).getSubscription() : null
}

export async function enablePush(): Promise<void> {
	if ((await Notification.requestPermission()) !== 'granted')
		throw new Error(__('Allow notifications for this site in your browser.'))
	const key: string = await call('lms.lms.push.get_public_key')
	const subscription = await (
		await manager()
	).subscribe({
		userVisibleOnly: true,
		applicationServerKey: bytes(key),
	})
	const { endpoint, keys } = subscription.toJSON()
	await call('lms.lms.push.subscribe', {
		endpoint,
		p256dh: keys?.p256dh,
		auth: keys?.auth,
	})
}

export async function disablePush(): Promise<void> {
	const subscription = await currentSubscription()
	if (!subscription) return
	await call('lms.lms.push.unsubscribe', { endpoint: subscription.endpoint })
	await subscription.unsubscribe()
}
