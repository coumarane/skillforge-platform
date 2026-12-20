import { expect, test } from "@playwright/test";
import { required, signIn } from "./helpers";

test("automatic deletion is off until an administrator activates it with a period", async ({ page }) => {
  await signIn(page, "admin@acme.test", required("SKILLFORGE_E2E_PASSWORD"));
  await page.goto("/orgs/acme/settings");
  await expect(page.getByText(/Automatic deletion is off/)).toBeVisible();
  const days = page.getByLabel("Retention days");
  const toggle = page.getByLabel("Delete candidate data automatically after the retention period");
  await days.fill("");
  await toggle.check();
  await expect(page.getByText("Deletion cannot be undone")).toBeVisible();
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText(/Enter a retention period to turn on automatic deletion/)).toBeVisible();
  await days.fill("30");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText(/Automatic deletion is on/)).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Retention days")).toHaveValue("30");
  await expect(page.getByLabel("Delete candidate data automatically after the retention period")).toBeChecked();
  await page.getByLabel("Delete candidate data automatically after the retention period").uncheck();
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText(/Automatic deletion is off/)).toBeVisible();
});
