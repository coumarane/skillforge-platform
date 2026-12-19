import { expect, type Browser, type Page } from "@playwright/test";

export function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is required`);
  return value;
}

export async function signIn(page: Page, email: string, password: string): Promise<void> {
  await page.goto("/sign-in");
  await page.getByRole("link", { name: "Continue to sign in" }).click();
  await page.getByLabel("Username or email").fill(email);
  await page.getByRole("textbox", { name: "Password" }).fill(password);
  await page.getByRole("button", { name: "Sign In" }).click();
  const chooser = page.getByRole("heading", { name: "Choose an organization" });
  const mainNav = page.getByRole("navigation", { name: "Main" });
  const menu = page.getByRole("button", { name: "Menu" });
  await expect(chooser.or(mainNav).or(menu)).toBeVisible();
  if (await chooser.isVisible()) {
    await page.getByRole("button", { name: /Acme Engineering/ }).click();
  }
  await expect(mainNav.or(menu)).toBeVisible();
}

export async function signOut(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Sign out" }).click();
  const logout = page.getByRole("button", { name: "Logout" });
  await logout.waitFor({ timeout: 10_000 }).catch(() => undefined);
  if (await logout.isVisible().catch(() => false)) {
    await logout.click();
  }
}

export async function createKeycloakUser(email: string, password: string, firstName: string, lastName: string): Promise<void> {
  const issuer = required("SKILLFORGE_E2E_KEYCLOAK");
  const adminPassword = required("SKILLFORGE_E2E_KEYCLOAK_ADMIN_PASSWORD");
  const origin = issuer.replace(/\/realms\/.*$/, "");
  const tokenResponse = await fetch(`${origin}/realms/master/protocol/openid-connect/token`, {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      client_id: "admin-cli",
      username: "admin",
      password: adminPassword,
      grant_type: "password",
    }),
  });
  if (!tokenResponse.ok) throw new Error(`Keycloak admin login failed (${tokenResponse.status})`);
  const token = ((await tokenResponse.json()) as { access_token: string }).access_token;
  const created = await fetch(`${origin}/admin/realms/skillforge/users`, {
    method: "POST",
    headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
    body: JSON.stringify({
      username: email,
      email,
      emailVerified: true,
      enabled: true,
      firstName,
      lastName,
      credentials: [{ type: "password", value: password, temporary: false }],
    }),
  });
  if (created.status !== 201) throw new Error(`Keycloak user create failed (${created.status})`);
}

export async function invitationLink(recipient: string): Promise<string> {
  const mailpit = required("SKILLFORGE_E2E_MAILPIT");
  const deadline = Date.now() + 30_000;
  while (Date.now() < deadline) {
    const listed = await fetch(`${mailpit}/api/v1/messages`);
    if (listed.ok) {
      const body = (await listed.json()) as { messages?: { ID: string; To: { Address: string }[] }[] };
      const match = (body.messages ?? []).find((message) => message.To.some((row) => row.Address === recipient));
      if (match) {
        const detail = await fetch(`${mailpit}/api/v1/message/${match.ID}`);
        const message = (await detail.json()) as { Text?: string; HTML?: string };
        const text = `${message.Text ?? ""}\n${message.HTML ?? ""}`;
        const found = text.match(/https?:\/\/[^"'\\\s]+\/exam\/invite\?token=[^"'\\\s]+/);
        if (found) return found[0];
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error("Mailpit did not receive the invitation link");
}

export async function acceptStaffInvite(browser: Browser, acceptUrl: string, email: string, password: string): Promise<void> {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto(acceptUrl);
  await expect(page.getByRole("heading", { name: "Join this organization" })).toBeVisible();
  await page.getByRole("button", { name: "Continue to sign in" }).click();
  await page.getByLabel("Username or email").fill(email);
  await page.getByRole("textbox", { name: "Password" }).fill(password);
  await page.getByRole("button", { name: "Sign In" }).click();
  await expect(page.getByRole("navigation", { name: "Main" }).or(page.getByRole("button", { name: "Menu" }))).toBeVisible();
  await context.close();
}
