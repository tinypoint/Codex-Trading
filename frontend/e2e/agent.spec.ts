import { expect, test, type Page } from "@playwright/test";

async function send(page: Page, prompt: string) {
  const input = page.getByRole("textbox", { name: "Message Codex" });
  await input.fill(prompt);
  await page.getByRole("button", { name: "Send message" }).click();
}

async function decide(page: Page, label: "Accept" | "Decline") {
  const responsePromise = page.waitForResponse(
    (response) => response.url().includes("/approvals/") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: label, exact: true }).click();
  const response = await responsePromise;
  expect(response.ok(), await response.text()).toBe(true);
}

test("Codex browser workflow survives approvals, refresh, interrupt, and backtest report", async ({ page }) => {
  await page.goto("/agent");
  await expect(page.getByRole("textbox", { name: "Message Codex" })).toBeVisible();

  await send(page, "hello browser");
  await expect(page.getByText("Deterministic Codex response").last()).toBeVisible();
  await expect(page.getByText(/health/i).last()).toBeVisible();

  await send(page, "approval accept");
  await expect(page.getByRole("region", { name: "Codex approval request" }).last()).toBeVisible();
  await page.reload();
  await expect(page.getByRole("region", { name: "Codex approval request" }).last()).toBeVisible();
  await decide(page, "Accept");
  await expect(page.getByText("accept", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Send message" })).toBeVisible();

  await send(page, "approval decline");
  await decide(page, "Decline");
  await expect(page.getByText("decline", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Send message" })).toBeVisible();

  await send(page, "approval interrupt");
  await expect(page.getByRole("button", { name: "Interrupt turn" })).toBeVisible();
  await page.getByRole("button", { name: "Interrupt turn" }).click();
  await expect(page.getByRole("button", { name: "Send message" })).toBeVisible();
  // Resolve the interrupted turn's still-pending server request so the fixture
  // and browser both end fail-closed with no approval leaking into another run.
  await decide(page, "Decline");
  await expect(page.getByRole("button", { name: "Interrupt turn" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Send message" })).toBeVisible();

  await send(page, "run backtest");
  const report = page.getByRole("link", { name: /Full Report/i });
  await expect(report).toBeVisible();
  await report.click();
  await expect(page).toHaveURL(/\/runs\/e2e-run$/);
  await expect(page.getByText("e2e-run", { exact: false }).first()).toBeVisible();
});
