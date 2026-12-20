import { test } from "@playwright/test";
import { required, signIn } from "./helpers";
import { checkPage } from "./quality";

const SCREENS = [
  ["overview", "/orgs/acme"],
  ["members", "/orgs/acme/settings/members"],
  ["teams", "/orgs/acme/settings/teams"],
  ["settings", "/orgs/acme/settings"],
  ["challenges", "/orgs/acme/challenges"],
  ["challenge editor (new)", "/orgs/acme/challenges/new"],
  ["events", "/orgs/acme/events"],
  ["template editor (new)", "/orgs/acme/events/templates/new"],
  ["candidates", "/orgs/acme/candidates"],
  ["positions", "/orgs/acme/candidates/positions"],
  ["reports", "/orgs/acme/reports"],
  ["audit log", "/orgs/acme/audit"],
] as const;

test("sign-in page meets WCAG 2.1 AA and fits every viewport", async ({ page }) => {
  await page.goto("/sign-in");
  await checkPage(page, "sign-in");
});

test("staff screens meet WCAG 2.1 AA and fit every viewport", async ({ page }) => {
  await signIn(page, "admin@acme.test", required("SKILLFORGE_E2E_PASSWORD"));
  for (const [name, path] of SCREENS) {
    await page.goto(path);
    await page.locator("#content").waitFor();
    await checkPage(page, name);
  }
});
