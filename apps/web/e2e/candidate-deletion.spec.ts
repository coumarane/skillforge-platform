import { expect, test } from "@playwright/test";
import { required, signIn } from "./helpers";

test("an administrator deletes a candidate from the Candidates screen", async ({ page }) => {
  const suffix = Date.now().toString(36);
  const email = `delete-me-${suffix}@example.test`;
  const name = `Delete Me ${suffix}`;
  await signIn(page, "admin@acme.test", required("SKILLFORGE_E2E_PASSWORD"));
  await page.goto("/orgs/acme/candidates");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Display name").fill(name);
  await page.getByRole("button", { name: "Create candidate" }).click();
  await expect(page.getByRole("cell", { name: email })).toBeVisible();
  await page.getByRole("button", { name: `Delete ${name}` }).click();
  await expect(page.getByRole("dialog")).toContainText("cannot be undone");
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("Deletion requested")).toBeVisible();
  // The worker erases the profile in the background; the email disappears from the list.
  await expect(async () => {
    await page.reload();
    await expect(page.getByRole("cell", { name: email })).toHaveCount(0);
  }).toPass({ timeout: 30_000 });
});
