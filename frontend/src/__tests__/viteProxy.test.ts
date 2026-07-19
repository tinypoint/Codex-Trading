import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

describe("Vite API proxy config", () => {
  const configPath = path.resolve(__dirname, "../../vite.config.ts");
  const config = fs.readFileSync(configPath, "utf8");

  it("proxies the Codex thread and read-only trading APIs", () => {
    expect(config).toContain('"/sessions"');
    expect(config).toContain('"/trading"');
  });

  it("does not restore removed harness endpoints", () => {
    const removed = ["channels", "settings/llm", "settings/data-sources"];
    for (const path of removed) expect(config).not.toContain(`"/${path}"`);
  });
});
