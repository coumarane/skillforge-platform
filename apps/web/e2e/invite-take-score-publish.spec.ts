import { expect, test } from "@playwright/test";
import { checkPage } from "./quality";
import { acceptStaffInvite, createKeycloakUser, invitationLink, required, signIn, signOut } from "./helpers";

test("invite, take, score and publish through Mailpit", async ({ browser, page }) => {
  const password = required("SKILLFORGE_E2E_PASSWORD");
  const suffix = Date.now().toString(36);
  const authorEmail = `author-${suffix}@acme.test`;
  const recruiterEmail = `recruiter-${suffix}@acme.test`;
  const interviewerEmail = `interviewer-${suffix}@acme.test`;
  const candidateEmail = `candidate-${suffix}@example.test`;
  const otherEmail = `other-${suffix}@example.test`;
  const challengeTitle = `Playwright free text ${suffix}`;
  const templateTitle = `Playwright template ${suffix}`;

  await createKeycloakUser(authorEmail, password, "Pat", "Author");
  await createKeycloakUser(recruiterEmail, password, "Riley", "Recruiter");
  await createKeycloakUser(interviewerEmail, password, "Indigo", "Interviewer");

  await signIn(page, "admin@acme.test", password);
  await page.getByRole("link", { name: "Members", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Invite a colleague" })).toBeVisible();
  let previousAcceptUrl = "";
  for (const [email, role] of [
    [authorEmail, "Challenge Author"],
    [recruiterEmail, "Recruiter"],
    [interviewerEmail, "Interviewer"],
  ] as const) {
    const emailBox = page.getByRole("textbox", { name: "Email" });
    await emailBox.fill(email);
    await expect(emailBox).toHaveValue(email);
    for (const name of ["Organization Administrator", "Challenge Author", "Recruiter", "Interviewer", "Auditor"]) {
      const box = page.getByRole("checkbox", { name });
      if (name === role) await box.check();
      else await box.uncheck();
    }
    await page.getByRole("button", { name: "Send invitation" }).click();
    const acceptLink = page.locator("#content p.font-mono");
    await expect(acceptLink).toContainText("/staff/invite?token=");
    await expect(acceptLink).not.toHaveText(previousAcceptUrl);
    const acceptUrl = await acceptLink.innerText();
    previousAcceptUrl = acceptUrl;
    await acceptStaffInvite(browser, acceptUrl, email, password);
  }
  await signOut(page);

  const author = await browser.newContext();
  const authorPage = await author.newPage();
  await signIn(authorPage, authorEmail, password);
  await authorPage.getByRole("link", { name: "Challenges", exact: true }).click();
  await authorPage.getByRole("link", { name: "New challenge" }).click();
  await authorPage.getByLabel("Slug").fill(`pw-free-${suffix}`);
  await authorPage.getByLabel("Title").fill(challengeTitle);
  await authorPage.getByLabel("Type").selectOption("free_text");
  await authorPage.getByLabel("Instructions").fill("Describe the rollback.");
  await authorPage.getByLabel("Maximum score").fill("5");
  await authorPage.getByRole("button", { name: "Save draft" }).click();
  await expect(authorPage.getByRole("button", { name: "Publish" })).toBeVisible();
  await authorPage.getByRole("button", { name: "Publish" }).click();
  await authorPage.getByRole("button", { name: "Publish" }).last().click();
  await expect(authorPage.locator("#content").getByText("Published", { exact: true })).toBeVisible();
  await author.close();

  const recruiter = await browser.newContext();
  const recruiterPage = await recruiter.newPage();
  await signIn(recruiterPage, recruiterEmail, password);
  await recruiterPage.getByRole("link", { name: "Assessments", exact: true }).click();
  await recruiterPage.getByRole("link", { name: "New template" }).click();
  await recruiterPage.getByLabel("Title").fill(templateTitle);
  await recruiterPage.getByLabel("Duration in seconds").fill("600");
  await recruiterPage.getByRole("button", { name: "Save template" }).click();
  await recruiterPage.getByLabel("Published version").selectOption({ label: challengeTitle });
  await recruiterPage.getByRole("button", { name: "Add published item" }).click();
  await expect(recruiterPage.getByRole("button", { name: "Open a window" })).toBeVisible();
  await recruiterPage.getByRole("button", { name: "Open a window" }).click();
  await expect(recruiterPage.getByLabel("Candidate email")).toBeVisible();
  await recruiterPage.getByLabel("Candidate email").fill(candidateEmail);
  await recruiterPage.getByRole("button", { name: "Send invitation" }).click();
  await expect(recruiterPage.locator("#content").getByText("Invitation sent")).toBeVisible();
  await recruiterPage.getByLabel("Candidate email").fill(otherEmail);
  await recruiterPage.getByRole("button", { name: "Send invitation" }).click();
  await expect(recruiterPage.locator("#content").getByText("Invitation sent")).toBeVisible();
  await recruiter.close();

  const candidateLink = await invitationLink(candidateEmail);
  const otherLink = await invitationLink(otherEmail);
  expect(candidateLink).toContain("/exam/invite?token=");

  const candidate = await browser.newContext();
  const candidatePage = await candidate.newPage();
  await candidatePage.goto(candidateLink);
  await expect(candidatePage.getByLabel("Answer")).toBeVisible();
  await checkPage(candidatePage, "examination shell");
  await candidatePage.getByLabel("Answer").fill("The deploy rolled out a bad config.");
  await expect(candidatePage.getByText("Saved")).toBeVisible();
  await candidatePage.getByRole("button", { name: "Submit answers" }).click();
  await candidatePage.getByRole("button", { name: "Submit", exact: true }).click();
  await expect(candidatePage.getByText("Your answers were submitted")).toBeVisible();
  const attemptUrl = candidatePage.url();
  await candidatePage.getByRole("link", { name: "View report" }).click();
  await expect(candidatePage.getByText("Your report is not published yet.")).toBeVisible();
  await checkPage(candidatePage, "candidate report (pending)");

  const interviewer = await browser.newContext();
  const interviewerPage = await interviewer.newPage();
  await signIn(interviewerPage, interviewerEmail, password);
  await interviewerPage.getByRole("link", { name: "Reports", exact: true }).click();
  await interviewerPage.getByRole("row", { name: `Open ${templateTitle}` }).click();
  await expect(interviewerPage.getByRole("row", { name: `Open ${candidateEmail}` })).toBeVisible({ timeout: 30_000 });
  await interviewerPage.getByRole("row", { name: `Open ${candidateEmail}` }).click();
  await expect(interviewerPage.getByText("The deploy rolled out a bad config.")).toBeVisible({ timeout: 30_000 });
  await expect(interviewerPage.getByRole("button", { name: "Publish report" })).toBeDisabled();
  await checkPage(interviewerPage, "scoring screen");
  await interviewerPage.getByLabel(/Score/).fill("4");
  await interviewerPage.getByRole("button", { name: "Save score" }).click();
  await expect(interviewerPage.getByRole("button", { name: "Publish report" })).toBeEnabled();
  await interviewerPage.getByRole("button", { name: "Publish report" }).click();
  await expect(interviewerPage.locator("#content").getByText("Published", { exact: true })).toBeVisible();
  await interviewer.close();

  await candidatePage.goto(`${attemptUrl.replace(/\/$/, "")}/report`);
  await expect(candidatePage.getByText("Score: 4 / 5")).toBeVisible({ timeout: 30_000 });
  await checkPage(candidatePage, "candidate report (published)");
  await expect(candidatePage.locator("body")).not.toContainText("correctOptionIds");

  const other = await browser.newContext();
  const otherPage = await other.newPage();
  await otherPage.goto(otherLink);
  await expect(otherPage.getByLabel("Answer")).toBeVisible();
  await otherPage.goto(`${attemptUrl.replace(/\/$/, "")}/report`);
  await expect(otherPage.getByText("Score: 4 / 5")).toHaveCount(0);
  await other.close();
  await candidate.close();
});
