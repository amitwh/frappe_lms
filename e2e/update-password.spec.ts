import { createHash } from "node:crypto";
import { request as playwrightRequest } from "@playwright/test";
import type { APIRequestContext, Browser } from "@playwright/test";
import { test, expect } from "./fixtures";
import { csrfToken } from "./helpers";
import { authFile, baseURL } from "./config";

// Unique per run: a crashed earlier run must not leave a User whose stored
// key hash matches this run's link.
const runToken = Date.now();
const EMAIL = `pw-page-${runToken}@example.com`;
const RAW_KEY = `pw-page-key-${runToken}`;
const PASSWORD = "Eastern-Heron-42";

test.describe("set-password page", () => {
	test.describe.configure({ mode: "serial" });

	let api: APIRequestContext;

	// The learner the invitation mail reaches has no session and no stored
	// sign-in; every POST that builds their account comes from the admin
	// session global.setup.ts established, through the same two whitelisted
	// client methods a real setup script would use.
	test.beforeAll(async (_, testInfo) => {
		testInfo.setTimeout(60000);
		api = await playwrightRequest.newContext({
			baseURL,
			storageState: authFile,
		});
		const headers = { "X-Frappe-CSRF-Token": await csrfToken(api) };

		// frappe.client.insert is the whitelisted method that creates a
		// document over the API.
		const inserted = await api.post("/api/method/frappe.client.insert", {
			headers,
			form: {
				doc: JSON.stringify({
					doctype: "User",
					email: EMAIL,
					first_name: "Set Password",
					enabled: 1,
					user_type: "Website User",
					send_welcome_email: false,
				}),
			},
		});
		expect(inserted.ok()).toBeTruthy();

		// Stamp what the mail would have carried: the raw key stays in the
		// URL, the User stores its sha256. The generation time is UTC-naive
		// while the site may run IST, but the expiry window is days, so the
		// difference cannot age the link while the test runs.
		const hashed = createHash("sha256").update(RAW_KEY).digest("hex");
		const stamped = await api.post("/api/method/frappe.client.set_value", {
			headers,
			form: {
				doctype: "User",
				name: EMAIL,
				fieldname: JSON.stringify({
					reset_password_key: hashed,
					last_reset_password_key_generated_on: new Date()
						.toISOString()
						.slice(0, 19)
						.replace("T", " "),
				}),
			},
		});
		expect(stamped.ok()).toBeTruthy();
	});

	test.afterAll(async () => {
		// Best effort by design, like deleteLeftovers: a cleanup that fails
		// would bury the failure that made it run.
		if (api) {
			try {
				const headers = { "X-Frappe-CSRF-Token": await csrfToken(api) };
				await api.post("/api/method/frappe.client.delete", {
					headers,
					form: { doctype: "User", name: EMAIL },
				});
			} catch {
				// Nothing to do: see above.
			} finally {
				await api.dispose();
			}
		}
	});

	test("accepts an autofilled password and signs the learner in", async ({
		browser,
	}) => {
		// No storageState: a fresh context is the invited learner's phone, with
		// no session and nothing to autofill from but the page's own username
		// field.
		const context = await browser.newContext({ baseURL });
		const page = await context.newPage();
		await page.goto(`/update-password?key=${RAW_KEY}`);

		await expect(page.getByTestId("set-password-email")).toHaveValue(EMAIL);
		await expect(page.getByText("Create your password")).toBeVisible();

		// fill() fires `input` alone — no key events — which is exactly the
		// autofill / suggested-strong-password case the framework's keyup-only
		// listener left the Save button disabled for.
		await page.getByTestId("set-password-new").fill(PASSWORD);
		await page.getByTestId("set-password-confirm").fill(PASSWORD);

		const save = page.getByTestId("set-password-save");
		await expect(save).toBeEnabled();
		await save.click();

		// update_password signs the learner in and sends a Website User to
		// their dashboard, under the SPA's path.
		await page.waitForURL(/\/lms/, { timeout: 20000 });

		const who = await context.request.get(
			"/api/method/frappe.auth.get_logged_user"
		);
		expect(who.ok()).toBeTruthy();
		expect((await who.json()).message).toBe(EMAIL);

		await context.close();
	});
});
