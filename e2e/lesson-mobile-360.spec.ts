import { test, expect } from "./fixtures";
import { waitForApiCall } from "./helpers";
import { baseURL } from "./config";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type { Page, Route } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// --- Seed contract (e2e/seed_phase1.py) ------------------------------------
//
// The spec runs against a freshly seeded site (`bench execute
// "__import__('importlib').import_module('e2e.seed_phase1').seed"`), which
// publishes one course with a video lesson (1-1), a plain lesson (1-2) and a
// protected-video lesson (2-1), and enrolls the learner the run signs in as
// (PLAYWRIGHT_TEST_USER). Lesson 1-1 must still be incomplete for the
// completion-card scenario to have something to complete, so re-seed between
// full runs.

const COURSE = "phase-1-gate-course";
const lessonUrl = (chapter: number, lesson: number) =>
	`/lms/courses/${COURSE}/learn/${chapter}-${lesson}`;
const ADMIN_PASSWORD = process.env.PHASE1_ADMIN_PASSWORD || "admin";

// Pause-point scenario: real playback, because the skip guard advances its
// furthest point only while the video actually plays.
const PAUSE_AT_SECONDS = 4;

test.describe.configure({ mode: "serial" });
test.use({
	viewport: { width: 360, height: 740 },
	launchOptions: {
		// Scenario 1 and 2 drive playback from script; without this the
		// play() call is refused under headless autoplay policy.
		args: ["--autoplay-policy=no-user-gesture-required"],
	},
});

// --- Test media, served from the repo ---------------------------------------
//
// The bench's dev server ignores HTTP Range requests, and Chromium refuses to
// seek in media it was served without them — the resume scenario needs real
// seeks, so this spec serves its own media from e2e/fixtures/phase1/ with
// proper 206 semantics, intercepting the /files/phase1/ URLs the seed writes
// into the lesson. The interception is harness plumbing, not a product
// bypass: the gated playback and caption endpoints themselves are pinned by
// the Python suite, and every assertion here runs against the real UI.

const MEDIA_DIR = path.join(__dirname, "fixtures", "phase1");
const MEDIA_TYPES: Record<string, string> = {
	".mp4": "video/mp4",
	".ts": "video/mp2t",
};

function mediaPathFromUrl(url: string): string | null {
	const pathname = new URL(url).pathname;
	const suffix = pathname.match(/^\/files\/phase1\/(.+)$/)?.[1];
	if (!suffix || !/^(clip\.mp4|hls\/seg[0-2]\.ts)$/.test(suffix)) return null;
	const candidate = path.join(MEDIA_DIR, suffix);
	return fs.existsSync(candidate) ? candidate : null;
}

// Chromium asks for ranges once the first response advertises Accept-Ranges,
// and a range request must be answered 206 with the exact byte slice — a
// plain 200 would leave the video unseekable, which is the very thing this
// detour exists to avoid.
async function serveMediaFile(route: Route): Promise<void> {
	const file = mediaPathFromUrl(route.request().url());
	if (!file) return route.continue();
	const bytes = await fs.promises.readFile(file);
	const range = route.request().headers()["range"];
	const contentType = MEDIA_TYPES[path.extname(file)] ?? "application/octet-stream";
	if (range) {
		const match = /bytes=(\d*)-(\d*)/.exec(range);
		const start = match?.[1] ? parseInt(match[1]) : 0;
		const end = Math.min(
			match?.[2] ? parseInt(match[2]) : bytes.length - 1,
			bytes.length - 1
		);
		const slice = bytes.subarray(start, end + 1);
		return route.fulfill({
			status: 206,
			headers: {
				"Content-Type": contentType,
				"Content-Length": String(slice.length),
				"Content-Range": `bytes ${start}-${end}/${bytes.length}`,
				"Accept-Ranges": "bytes",
			},
			body: slice,
		});
	}
	return route.fulfill({
		status: 200,
		headers: {
			"Content-Type": contentType,
			"Content-Length": String(bytes.length),
			"Accept-Ranges": "bytes",
		},
		body: bytes,
	});
}

// This bench ships with telemetry refused (403), and a refused fetch lands in
// the console as an error, which the shared fixtures read as a failure. Serve
// it empty the way fixtures.ts already serves the hosted telemetry client.
// The flow harness's launcher bundle is likewise a bench-only artifact whose
// frappe dist is not built here; neither is app code under test.
async function installHarnessStubs(page: Page): Promise<void> {
	await page.route("**/api/method/frappe.utils.telemetry**", (route) =>
		route.fulfill({
			status: 200,
			contentType: "application/json",
			body: "{}",
		})
	);
	await page.route("**/flow_launcher.bundle.js", (route) =>
		route.fulfill({
			status: 200,
			contentType: "application/javascript",
			body: "",
		})
	);
}

const mediaFileFor = (page: Page) => page.route("**/files/phase1/**", serveMediaFile);

// --- Protected-video doubles (captions scenario only) -----------------------
//
// Scenario 3 exercises the CC menu through route interception, as sanctioned
// for this environment: the player must reach `ready` (a minted playlist) and
// the menu must be fed a real listing shape. A minted playlist is a media
// playlist whose segment URIs point at the intercepted real bytes above; the
// listing carries the gated URL shape (`pt=` token parameter) the backend
// mints, so the `<track>` src assertion pins the real contract.
const CAPTION_TRACKS = [
	{ language_code: "en", label: "English" },
	{ language_code: "hi", label: "Hindi" },
];
const VTT_BODY =
	"WEBVTT\n\n00:00:01.000 --> 00:00:04.000\nHello from the captions fixture";

function gatedCaptionUrl(asset: string, lang: string): string {
	return (
		`/api/method/lms.lms.api_media.get_media_caption` +
		`?asset=${encodeURIComponent(asset)}&lang=${lang}&pt=spec-listing-token`
	);
}

async function stubProtectedMedia(page: Page, asset: string): Promise<void> {
	await mediaFileFor(page);
	await page.route("**/api/method/lms.lms.api_media.get_media_playlist*", (route) => {
		const origin = new URL(page.url()).origin;
		const playlist = [
			"#EXTM3U",
			"#EXT-X-VERSION:3",
			"#EXT-X-TARGETDURATION:4",
			"#EXT-X-MEDIA-SEQUENCE:0",
			"#EXT-X-PLAYLIST-TYPE:VOD",
			...[0, 1, 2].map(
				(index) => `#EXTINF:4.000000,\n${origin}/files/phase1/hls/seg${index}.ts`
			),
			"#EXT-X-ENDLIST",
		].join("\n");
		return route.fulfill({
			status: 200,
			contentType: "application/vnd.apple.mpegurl",
			body: playlist,
		});
	});
	await page.route("**/api/method/lms.lms.api_media.get_media_captions*", (route) =>
		route.fulfill({
			status: 200,
			contentType: "application/json",
			body: JSON.stringify(
				CAPTION_TRACKS.map((track) => ({
					...track,
					url: gatedCaptionUrl(asset, track.language_code),
				}))
			),
		})
	);
	await page.route("**/api/method/lms.lms.api_media.get_media_caption?*", (route) =>
		route.fulfill({
			status: 200,
			contentType: "text/vtt",
			body: VTT_BODY,
		})
	);
}

// --- Lesson page helpers -----------------------------------------------------

const lessonVideo = (page: Page) => page.locator(".video-block video");

// readyState 2 (HAVE_CURRENT_DATA), not just metadata: the resume seek needs
// data on screen to be observable, and play() needs it to advance.
const waitForVideoData = (page: Page) =>
	page.waitForFunction(() => {
		const video = document.querySelector(".video-block video");
		return !!video && video.readyState >= 2;
	});

test.describe("Lesson at 360px — phase 1 surfaces", () => {
	// The instructor context for the landscape editor scenario; the rest of
	// the file runs in the project's storage state (the seeded learner).
	const adminAuthFile = "playwright/.auth/phase1-admin.json";
	test.beforeAll(async ({ playwright }) => {
		const api = await playwright.request.newContext({ baseURL });
		const response = await api.post("/api/method/login", {
			form: { usr: "Administrator", pwd: ADMIN_PASSWORD },
		});
		if (!response.ok()) {
			throw new Error(
				`Admin login failed: ${response.status()} ${await response.text()}`
			);
		}
		fs.mkdirSync(path.dirname(adminAuthFile), { recursive: true });
		fs.writeFileSync(adminAuthFile, JSON.stringify(await api.storageState()));
		await api.dispose();
	});

	test("resume chip appears and seek lands at the pause point", async ({
		page,
	}) => {
		test.setTimeout(90_000);
		await installHarnessStubs(page);
		await mediaFileFor(page);
		await page.goto(lessonUrl(1, 1));
		await expect(page.locator("h1")).toContainText("Continuity Video Lesson");
		await waitForVideoData(page);

		// Play for a few seconds, then pause: the pause point the tracker
		// stores is wherever playback stopped.
		await lessonVideo(page).evaluate((video) => {
			void video.play();
		});
		await page.waitForFunction(
			(threshold) => {
				const video = document.querySelector(".video-block video");
				return !!video && video.currentTime >= threshold;
			},
			PAUSE_AT_SECONDS,
			{ timeout: 30_000 }
		);
		await lessonVideo(page).evaluate((video) => video.pause());
		const pausePoint = await lessonVideo(page).evaluate(
			(video) => video.currentTime
		);
		expect(pausePoint).toBeGreaterThanOrEqual(PAUSE_AT_SECONDS);

		// Leave through the app: the phone pager's Next fires the tracking
		// call on the way out (goToLessonNumber -> trackVideoWatchDuration).
		const tracked = waitForApiCall(page, "track_video_watch_duration");
		await page.getByRole("button", { name: "Next lesson" }).click();
		await tracked;
		await expect(page).toHaveURL(/learn\/1-2$/);

		// Back to the lesson: it must come back at the stored pause point.
		await page.getByRole("button", { name: "Previous lesson" }).click();
		await expect(page).toHaveURL(/learn\/1-1$/);
		await expect(lessonVideo(page)).toBeVisible();
		await waitForVideoData(page);
		// The video is paused, so once the resume seek lands the position is
		// stable; poll for the lower bound, then pin the tolerance once.
		await expect
			.poll(() => lessonVideo(page).evaluate((video) => video.currentTime), {
				timeout: 15_000,
			})
			.toBeGreaterThan(pausePoint - 1);
		const resumedAt = await lessonVideo(page).evaluate(
			(video) => video.currentTime
		);
		expect(resumedAt).toBeLessThan(pausePoint + 1.5);
	});

	test("completion card shows after seek-to-end with a working next", async ({
		page,
	}) => {
		test.setTimeout(90_000);
		await installHarnessStubs(page);
		await mediaFileFor(page);
		await page.goto(lessonUrl(1, 1));
		await expect(page.locator("h1")).toContainText("Continuity Video Lesson");
		await waitForVideoData(page);

		// Drive the video to its end; the ended handler marks progress and
		// the completion card (progress ring + Next) is the response.
		await lessonVideo(page).evaluate((video) => {
			video.currentTime = Math.max(video.duration - 0.75, 0);
			return video.play();
		});
		await page.waitForFunction(
			() => {
				const video = document.querySelector(".video-block video");
				return !!video && video.ended;
			},
			undefined,
			{ timeout: 30_000 }
		);
		const card = page.getByTestId("lesson-complete-card");
		await expect(card).toBeVisible();
		await expect(card.getByTestId("progress-ring-track")).toBeVisible();
		await expect(card.getByTestId("progress-ring-arc")).toBeVisible();
		await expect(card.getByTestId("progress-ring-label")).toContainText("%");

		// The card's Next is manual and lands on the following lesson route.
		await card.getByRole("button", { name: "Next lesson" }).click();
		await expect(page).toHaveURL(/learn\/1-2$/);
		await expect(page.locator("h1")).toContainText("After the Video Lesson");
	});

	test("CC menu opens and switches language", async ({ page }) => {
		test.setTimeout(90_000);
		await installHarnessStubs(page);
		// The asset name rides in the lesson body; read it the way the
		// learner's own page load does so the stubbed listing names the real
		// asset and the track-src assertion pins the served URL.
		const lesson = await page.request.get(
			`/api/method/lms.lms.utils.get_lesson?course=${COURSE}&chapter=2&lesson=1`
		);
		const { message } = (await lesson.json()) as {
			message: { content: string };
		};
		const asset = (
			JSON.parse(message.content).blocks as {
				type: string;
				data: { asset: string };
			}[]
		).find((block) => block.type === "protected_video")?.data.asset;
		expect(asset).toBeTruthy();

		await stubProtectedMedia(page, asset);
		await page.goto(lessonUrl(2, 1));

		const player = page.locator("[data-protected-video]");
		await expect(player).toBeVisible();
		const ccToggle = player.locator("[data-cc-toggle]");
		// The CC button exists only once the player is ready AND the listing
		// named at least one track — its presence is itself part of the gate.
		await expect(ccToggle).toBeVisible();

		// Open the menu and pick English.
		await ccToggle.click();
		const menu = player.locator("[data-cc-menu]");
		await expect(menu).toBeVisible();
		await menu.getByRole("menuitemradio", { name: "English" }).click();

		// One track, the active language, and its src is the gated URL the
		// listing served for that language.
		const track = player.locator("video track");
		await expect(track).toHaveCount(1);
		await expect(track).toHaveAttribute("srclang", "en");
		const englishSrc = await track.getAttribute("src");
		expect(englishSrc).toBe(gatedCaptionUrl(asset, "en"));
		expect(englishSrc).toContain("pt=");

		// Switching languages re-creates the track with that language's URL.
		await ccToggle.click();
		await expect(menu).toBeVisible();
		await menu.getByRole("menuitemradio", { name: "Hindi" }).click();
		await expect(track).toHaveAttribute("srclang", "hi");
		await expect(track).toHaveAttribute(
			"src",
			gatedCaptionUrl(asset, "hi")
		);
	});

	test("quiz-in-video overlay opens in landscape without overlapping controls", async ({
		browser,
	}) => {
		test.setTimeout(90_000);
		const context = await browser.newContext({
			storageState: adminAuthFile,
			viewport: { width: 740, height: 360 },
		});
		const page = await context.newPage();
		await installHarnessStubs(page);
		await mediaFileFor(page);

		// The fixtures.ts monitoring only wraps the project's own page; the
		// instructor context is created here, so carry the same contract
		// (with the same benign-pattern exemptions).
		const pageErrors: string[] = [];
		const consoleNoise: string[] = [];
		page.on("pageerror", (error) => pageErrors.push(error.message));
		page.on("console", (message) => {
			if (message.type() !== "error" && message.type() !== "warning") return;
			const text = message.text();
			if (
				/ResizeObserver loop/.test(text) ||
				/WebSocket is closed before the connection is established/.test(text)
			) {
				return;
			}
			consoleNoise.push(`[${message.type()}] ${text}`);
		});

		try {
			await page.goto(lessonUrl(1, 1));
			await expect(page.locator("h1")).toContainText("Continuity Video Lesson");

			// The instructor's Editor View opens this lesson in the course
			// editor, where the video block gains "Add Quiz to Video". A
			// button and a link can host the label depending on the layout,
			// so accept either, as course_creation.spec.ts does for Settings.
			const editorView = page
				.getByRole("button", { name: "Editor View" })
				.or(page.getByRole("link", { name: "Editor View" }));
			await editorView.click();
			const addQuiz = page.getByRole("button", { name: "Add Quiz to Video" });
			await expect(addQuiz).toBeVisible();

			// Landscape phone: 740x360. The overlay's body is height-capped
			// and scrolls inside the frame instead of overflowing it.
			await addQuiz.click();
			const body = page.getByTestId("quiz-in-video-body");
			await expect(body).toBeVisible();
			const layout = await body.evaluate((element) => ({
				overflowY: getComputedStyle(element).overflowY,
				maxHeight: parseInt(getComputedStyle(element).maxHeight, 10),
				height: element.getBoundingClientRect().height,
			}));
			expect(layout.overflowY).toBe("auto");
			// The cap is max-height: 60vh — 216px at this height.
			expect(layout.maxHeight).toBeLessThanOrEqual(220);
			expect(layout.height).toBeLessThanOrEqual(360);

			// The Add/controls row sits inside the viewport, under the cap,
			// with room for its touch targets.
			const form = page.getByTestId("quiz-in-video-form");
			await expect(form).toBeVisible();
			const box = await form.boundingBox();
			expect(box).toBeTruthy();
			expect(box!.x).toBeGreaterThanOrEqual(0);
			expect(box!.y).toBeGreaterThanOrEqual(0);
			expect(box!.x + box!.width).toBeLessThanOrEqual(740);
			expect(box!.y + box!.height).toBeLessThanOrEqual(360);
			await expect(form.getByRole("button", { name: "Add" })).toBeVisible();
		} finally {
			expect(pageErrors, "Uncaught exception(s) from the page").toEqual([]);
			expect(consoleNoise, "Console errors or warnings from the page").toEqual(
				[]
			);
			await context.close();
		}
	});
});
