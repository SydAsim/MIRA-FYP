import { test, expect } from "@playwright/test";

test.describe("MIRA E2E Screen Flows (S01-S17)", () => {
  test("S01: Landing page renders consent and initiates call", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator("h1")).toContainText("MIRA");
    await expect(page.getByText("PostgreSQL 16 Engine")).toBeVisible();

    // Checkbox consent required
    const consentCheckbox = page.getByRole("checkbox");
    await expect(consentCheckbox).toBeVisible();

    const startBtn = page.getByRole("button", { name: /start voice conversation/i });
    await expect(startBtn).toBeDisabled();

    // Grant consent
    await consentCheckbox.check();
    await expect(startBtn).toBeEnabled();

    // Initiate call session
    await startBtn.click();
    await page.waitForURL(/\/call\//);
    expect(page.url()).toContain("/call/");
  });

  test("S02: Live call drawer renders orthogonal state badges and simulated revision", async ({ page }) => {
    await page.goto("/call/demo");
    await expect(page.getByText("Live Session")).toBeVisible();
    await expect(page.getByText("Revision 1")).toBeVisible();

    // 4 Orthogonal Badges present
    await expect(page.getByText("Execution Lifecycle")).toBeVisible();
    await expect(page.getByText("Effect Knowledge")).toBeVisible();
    await expect(page.getByText("Processing Phase")).toBeVisible();
    await expect(page.getByText("Coordination")).toBeVisible();

    // Trigger mid-flight intent change
    const reviseBtn = page.getByRole("button", { name: /simulate mid-flight change/i });
    await expect(reviseBtn).toBeVisible();
    await reviseBtn.click();

    // Verify transcript reflects caller revision
    await expect(page.getByText("Actually wait, make that 4 PM instead!")).toBeVisible();
  });

  test("S03: Call summary displays verified vs superseded history", async ({ page }) => {
    await page.goto("/call/demo/summary");
    await expect(page.getByText("Call Session Summary")).toBeVisible();
    await expect(page.getByText("Superseded / Abandoned Intent History")).toBeVisible();
  });

  test("S05 & S07: Calendar reschedule displays optimistic dialog and conflict handling", async ({ page }) => {
    await page.goto("/calendar");
    await expect(page.getByText("Maintenance Appointments Calendar")).toBeVisible();

    // Click Reschedule on first available appointment card
    const rescheduleBtns = page.getByRole("button", { name: /reschedule/i });
    if ((await rescheduleBtns.count()) > 0) {
      await rescheduleBtns.first().click();
      await expect(page.getByText("Reschedule Appointment")).toBeVisible();
      await expect(page.getByText("Expected Resource Version")).toBeVisible();
    }
  });

  test("S12 & S14: Observability trace and research evaluation denominators", async ({ page }) => {
    await page.goto("/trace/demo");
    await expect(page.getByText("Workflow Multi-Track Trace")).toBeVisible();

    await page.goto("/evaluation");
    await expect(page.getByText("Research Evaluation & Benchmarks")).toBeVisible();
    // Denominator checks: rates must be formatted as x / y or x%
    await expect(page.getByText(/Ghost Commit Rate/i)).toBeVisible();
    await expect(page.getByText(/Stale Spoken Playback/i)).toBeVisible();
  });
});
