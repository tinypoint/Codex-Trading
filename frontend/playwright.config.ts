import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: "http://127.0.0.1:18901",
    trace: "retain-on-failure",
  },
  webServer: {
    command: "uv run codex-trading serve --host 127.0.0.1 --port 18901",
    url: "http://127.0.0.1:18901/health",
    cwd: "..",
    env: {
      ...process.env,
      CODEX_HOME: `${process.cwd()}/../.codex`,
      CODEX_TRADING_ROOT: `${process.cwd()}/..`,
      CODEX_TRADING_CODEX_COMMAND: `${process.env.PYTHON || "python3"} tests/e2e/fake_app_server.py`,
    },
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  },
});
