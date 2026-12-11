import { expect, test, type Page } from "@playwright/test";

const apiKey = process.env.GHOSTSHIP_E2E_API_KEY;
const crewId = "e2e-fixture";
const mailSubject = "Ghostship E2E synthetic subject";
const mailBody = "SYNTHETIC_MAIL_BODY_SHOULD_NOT_RENDER";
const attachmentName = "SYNTHETIC_ATTACHMENT_NAME_SHOULD_NOT_RENDER.txt";
const attachment = "SYNTHETIC_ATTACHMENT_SHOULD_NOT_RENDER";

async function signIn(page: Page) {
  if (!apiKey) throw new Error("GHOSTSHIP_E2E_API_KEY is required for isolated Radar E2E");

  await page.goto("/");
  const apiKeyInput = page.getByRole("textbox", { name: "API Key" });
  await expect(apiKeyInput).toBeVisible();
  await expect.poll(() => page.locator("#csrf_token").inputValue()).not.toBe("");

  const protectedResponse = page.waitForResponse(response =>
    response.url().endsWith("/api/crews") && response.request().method() === "GET",
  );
  await apiKeyInput.fill(apiKey);
  await page.getByRole("button", { name: "Sign in" }).click();
  const response = await protectedResponse;
  expect(response.status()).toBe(200);
  const fleet = await response.json() as { crews?: Array<{ crew_id: string }> };
  expect(fleet.crews?.some(crew => crew.crew_id === crewId)).toBe(true);

  const session = (await page.context().cookies()).find(cookie => cookie.name === "gs_session");
  expect(session).toBeDefined();
  expect(session?.httpOnly).toBe(true);
}

test("Portal login submits CSRF and unlocks a protected Radar response", async ({ page }) => {
  await signIn(page);
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { name: "Ghostship Radar" })).toBeVisible();
});

test("Messages shows unavailable history until Retry recovers with subject-only data", async ({ page }) => {
  await signIn(page);

  let historyReads = 0;
  await page.route(`**/api/crews/${crewId}/mail-history`, async route => {
    historyReads += 1;
    if (historyReads === 1) {
      await route.fulfill({ status: 502, contentType: "application/json", body: JSON.stringify({ error: "mailbox history unavailable" }) });
      return;
    }
    await route.continue();
  });

  await page.goto(`/#crew=${crewId}`);
  await page.getByRole("button", { name: "Messages" }).click();
  await expect(page.getByText("Mailbox history unavailable.", { exact: true })).toBeVisible();
  await expect(page.getByText("No messages.", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Retry mailbox history" })).toBeVisible();

  await page.getByRole("button", { name: "Retry mailbox history" }).click();
  await expect(page.getByText(mailSubject, { exact: true })).toBeVisible();
  await expect(page.getByText(mailBody, { exact: true })).toHaveCount(0);
  await expect(page.getByText(attachmentName, { exact: true })).toHaveCount(0);
  await expect(page.getByText(attachment, { exact: true })).toHaveCount(0);
  expect(historyReads).toBe(2);
});
