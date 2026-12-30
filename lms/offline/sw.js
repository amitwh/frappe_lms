/* Offline lessons. Served at /lms-sw.js by lms.page_renderers.ServiceWorkerRenderer,
 * which puts `const LMS_PATH` in front of this file.
 *
 * The rules it keeps:
 * - The network always comes first; a saved copy is used only when it cannot be reached.
 * - A refusal from the server removes the saved copy.
 * - Protected video and protected documents are never stored.
 * - Logging in or out, or a different user, clears everything.
 */

/* global LMS_PATH */
const PREFIX = "lms-offline-v1-";
const SHELL = PREFIX + "shell";
const DATA = PREFIX + "data";
const ASSETS = PREFIX + "assets";
const MEDIA = PREFIX + "media";
const META = PREFIX + "meta";
const MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000;
const MAX_MEDIA_BYTES = 100 * 1024 * 1024;
const SAVED_AT = "x-lms-saved-at";
const SAVE_HEADER = "x-lms-save-offline";

// The reads a lesson needs. Anything else, writes above all, goes straight through.
const READS = new Set([
	"lms.lms.utils.get_lesson",
	"lms.lms.utils.get_course_outline",
	"lms.lms.utils.get_course_details",
	"lms.lms.utils.get_quiz_with_questions",
	"lms.lms.api.get_user_info",
	"lms.lms.api.get_translations",
	"lms.lms.api.get_branding",
	"lms.lms.api.get_sidebar_settings",
	"lms.lms.api.get_lms_settings",
	"lms.lms.api.get_certification_details",
	"lms.lms.utils.get_programs",
	"frappe.translate.get_boot_translations",
]);
const SESSION_CHANGES = new Set(["login", "logout"]);

const SERVE_RESOURCE =
	"lms.lms.doctype.course_lesson.course_lesson.serve_resource";

/** The method a URL calls, with the build's API namespace read back as `frappe.`. */
function methodOf(url) {
	const path = url.pathname.split("/api/method/")[1];
	if (!path) return "";
	if (path.startsWith("lms.") || !path.includes(".")) return path;
	return "frappe." + path.slice(path.indexOf(".") + 1);
}

/** One key for one question, however its parameters were written. */
async function dataKey(request, url, method) {
	const params = new URLSearchParams(url.search);
	if (request.method === "POST") {
		const body = await request.clone().text();
		let entries = [];
		try {
			entries = Object.entries(JSON.parse(body || "{}"));
		} catch {
			entries = [...new URLSearchParams(body)];
		}
		for (const [name, value] of entries) params.set(name, String(value));
	}
	const sorted = [...params]
		.filter(
			([name, value]) =>
				name !== "_" &&
				value &&
				value !== "null" &&
				value !== "undefined"
		)
		.sort(([a], [b]) => a.localeCompare(b));
	return `${url.origin}/__offline__/${method}?${new URLSearchParams(sorted)}`;
}

async function stamped(response) {
	const headers = new Headers(response.headers);
	headers.set(SAVED_AT, String(Date.now()));
	return new Response(await response.blob(), { status: 200, headers });
}

async function savedCopy(cacheName, key) {
	const cache = await caches.open(cacheName);
	const hit = await cache.match(key, { ignoreVary: true });
	if (!hit) return null;
	if (Date.now() - Number(hit.headers.get(SAVED_AT)) > MAX_AGE_MS) {
		await cache.delete(key, { ignoreVary: true });
		return null;
	}
	return hit;
}

/** Network first; keep what it says, fall back to what it last said. */
async function networkFirst(request, cacheName, key, { store = true } = {}) {
	let response;
	try {
		response = await fetch(request);
	} catch (error) {
		const hit = await savedCopy(cacheName, key);
		if (hit) return hit;
		throw error;
	}
	const cache = await caches.open(cacheName);
	if (response.status === 401 || response.status === 403) {
		await cache.delete(key, { ignoreVary: true });
	} else if (store && response.status === 200) {
		await cache.put(key, await stamped(response.clone()));
	}
	return response;
}

async function cacheFirst(request) {
	const cache = await caches.open(ASSETS);
	const hit = await cache.match(request, { ignoreVary: true });
	if (hit) return hit;
	const response = await fetch(request);
	if (response.status === 200) await cache.put(request, response.clone());
	return response;
}

/** The part of a saved file a player asked for. */
async function slice(response, range) {
	const match = /^bytes=(\d*)-(\d*)$/.exec(range || "");
	if (!match || (!match[1] && !match[2])) return response;
	const blob = await response.blob();
	const size = blob.size;
	const start = match[1]
		? Number(match[1])
		: Math.max(0, size - Number(match[2]));
	const end =
		match[1] && match[2] ? Math.min(Number(match[2]), size - 1) : size - 1;
	if (start > end || start >= size) {
		return new Response(null, {
			status: 416,
			headers: { "Content-Range": `bytes */${size}` },
		});
	}
	const headers = new Headers(response.headers);
	headers.set("Content-Range", `bytes ${start}-${end}/${size}`);
	headers.set("Content-Length", String(end - start + 1));
	headers.set("Accept-Ranges", "bytes");
	return new Response(blob.slice(start, end + 1), { status: 206, headers });
}

/** A lesson's own file. Stored only when the learner saves the course. */
async function media(request, url) {
	const key = url.href;
	const saving = request.headers.get(SAVE_HEADER);
	if (saving) {
		const response = await fetch(url.href, { credentials: "include" });
		const size = Number(response.headers.get("content-length") || 0);
		if (response.status === 200 && size <= MAX_MEDIA_BYTES) {
			const cache = await caches.open(MEDIA);
			await cache.put(key, await stamped(response.clone()));
		}
		return response;
	}
	try {
		const response = await fetch(request);
		if (response.status === 401 || response.status === 403) {
			await (await caches.open(MEDIA)).delete(key, { ignoreVary: true });
		}
		return response;
	} catch (error) {
		const hit = await savedCopy(MEDIA, key);
		if (hit) return slice(hit, request.headers.get("range"));
		throw error;
	}
}

async function wipe() {
	const names = await caches.keys();
	await Promise.all(
		// The build's files are the same for everyone.
		names
			.filter((n) => n.startsWith(PREFIX) && n !== ASSETS)
			.map((n) => caches.delete(n))
	);
}

async function setOwner(user) {
	const key = `${self.location.origin}/__offline__/owner`;
	const meta = await caches.open(META);
	const stored = await meta.match(key);
	const previous = stored ? await stored.text() : null;
	if (previous !== null && previous !== user) await wipe();
	await (await caches.open(META)).put(key, new Response(user));
}

function respond(request) {
	const url = new URL(request.url);
	if (url.origin !== self.location.origin) return null;

	const method = methodOf(url);
	if (
		SESSION_CHANGES.has(method) ||
		url.searchParams.get("cmd") === "web_logout"
	) {
		return wipe().then(() => fetch(request));
	}
	if (method === SERVE_RESOURCE || url.pathname.startsWith("/files/")) {
		return request.method === "GET" ? media(request, url) : null;
	}
	if (method) {
		if (!READS.has(method) || !["GET", "POST"].includes(request.method))
			return null;
		const copy = request.clone();
		return dataKey(copy, url, method).then((key) =>
			networkFirst(request, DATA, key)
		);
	}
	if (request.method !== "GET") return null;
	const inApp =
		url.pathname === LMS_PATH || url.pathname.startsWith(LMS_PATH + "/");
	if (request.mode === "navigate" && inApp) {
		return networkFirst(request, SHELL, `${url.origin}/__offline__/shell`);
	}
	if (url.pathname.startsWith("/assets/lms/frontend/assets/"))
		return cacheFirst(request);
	if (url.pathname.startsWith("/assets/"))
		return networkFirst(request, ASSETS, url.href);
	return null;
}

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) =>
	event.waitUntil(self.clients.claim())
);
self.addEventListener("message", (event) => {
	if (event.data?.type === "owner")
		event.waitUntil(setOwner(String(event.data.user)));
});
self.addEventListener("fetch", (event) => {
	const answer = respond(event.request);
	if (answer) event.respondWith(answer);
});

// Push notifications (lms/lms/push.py).
self.addEventListener("push", (event) => {
	let data = {};
	try {
		data = event.data?.json() ?? {};
	} catch {
		data = { body: event.data?.text() };
	}
	event.waitUntil(
		self.registration.showNotification("ConcreteInfo LMS", {
			body: data.body || "",
			icon: "/assets/lms/frontend/favicon.png",
			data: { url: data.url || LMS_PATH },
		})
	);
});

self.addEventListener("notificationclick", (event) => {
	event.notification.close();
	// Only ever a page of this site.
	const target = new URL(
		event.notification.data?.url || LMS_PATH,
		self.location.origin
	);
	if (target.origin !== self.location.origin) return;
	event.waitUntil(self.clients.openWindow(target.href));
});
