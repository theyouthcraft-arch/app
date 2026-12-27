import { test, expect } from "@playwright/test";

const FORBIDDEN_UI_TERMS = /\b(lean\s*4?|python\s+reference|ucum)\b/i;

test.describe("YouthCraft E2E", () => {
  test("Arjun demo persona loads Scorecard and hides internal engine terms", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "YouthCraft" })).toBeVisible();
    await page.getByRole("button", { name: /Arjun Mehta \(Demo\)/i }).click();

    await expect(page.getByText("Lab Youth Score")).toBeVisible();
    await expect(page.getByText("Your Life-years Gained")).toBeVisible();
    await expect(page.getByText(/Based on 12 verified labs/i)).toBeVisible();
    await expect(page.getByRole("alert")).toHaveCount(0);

    // Verify no internal engine names leak into any primary UI tab.
    for (const label of ["Quick Screen", "Missions", "Done & Dusted", "Upload Report", "Manual Entry", "Scorecard"]) {
      await page.getByRole("button", { name: label, exact: true }).click();
      const bodyText = await page.locator("body").innerText();
      expect(bodyText, `Forbidden internal term found on tab "${label}"`).not.toMatch(FORBIDDEN_UI_TERMS);
    }
  });

  test("Ananya demo persona surfaces critical lab safety banners", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /Ananya Rao \(Demo\)/i }).click();

    const alert = page.getByRole("alert");
    await expect(alert).toBeVisible();
    await expect(alert).toContainText(/Critical Lab Value Alert/i);
    await expect(alert).toContainText(/Hemoglobin/i);
    await expect(alert).toContainText(/Potassium/i);
  });

  test("Quick Screen, Missions check-in, Claim and Scorecard persist across reload", async ({ page }) => {
    // Only create synthetic test accounts against local ephemeral DB unless opted in.
    const base = process.env.BASE_URL || "";
    test.skip(!!base && !process.env.E2E_ALLOW_SIGNUP, "Skipping signup test against remote BASE_URL");

    const email = `e2e-${Date.now()}@example.com`;
    await page.goto("/");
    await page.getByRole("button", { name: "Create Account", exact: true }).click();
    await page.getByPlaceholder("Jane Doe").fill("E2E Tester");
    await page.getByPlaceholder("you@example.com").fill(email);
    await page.getByPlaceholder("••••••••").fill("StrongPass123!");
    await page.locator('form button[type="submit"]').click();

    await expect(page.getByText("Your Life-years Gained")).toBeVisible();

    // 1. Quick Screen: answer first question and commit
    await page.getByRole("button", { name: "Quick Screen", exact: true }).click();
    await expect(page.getByText("Phase 0 • Quick Screen")).toBeVisible();
    await page.getByRole("button", { name: "Often (weekly or more)" }).first().click();
    await expect(page.getByText(/450 d/)).toBeVisible();
    await page.getByRole("button", { name: "Commit: I'm in!" }).first().click();
    await expect(page.getByRole("button", { name: "I'm in!" }).first()).toBeVisible();

    // 2. Missions: check in and claim
    await page.getByRole("button", { name: "Missions", exact: true }).click();
    await expect(page.getByText("Mission Tracker")).toBeVisible();
    await page.getByRole("button", { name: "2", exact: true }).first().click();
    await expect(page.getByText(/Excellent:/i).first()).toBeVisible();
    await page.getByRole("button", { name: /Claim .*d/i }).first().click();

    // 3. Done & Dusted shows the claimed item
    await page.getByRole("button", { name: "Done & Dusted", exact: true }).click();
    await expect(page.getByText(/Claimed Actions \(1\)/i)).toBeVisible();

    // 4. Scorecard persists across reload
    await page.reload();
    await page.getByRole("button", { name: "Scorecard", exact: true }).click();
    await expect(page.getByText("1. Quick Screen (1/12)")).toBeVisible();
    await expect(page.getByText("3. Done & Dusted (1)")).toBeVisible();
    await expect(page.getByText(/1 check-in/i)).toBeVisible();
  });
});
