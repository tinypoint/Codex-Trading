import { render, screen } from "@testing-library/react";
import { Settings } from "../Settings";

const apiMock = vi.hoisted(() => ({ getSystemStatus: vi.fn() }));
vi.mock("@/lib/api", () => ({ api: apiMock }));

describe("Settings system status", () => {
  it("shows only redacted read-only diagnostics", async () => {
    apiMock.getSystemStatus.mockResolvedValue({
      codex_installed: true, codex_version: "codex 1.0", app_server_running: true,
      app_server_initialized: true, logged_in: true, config_present: true,
      codex_home: "/tmp/codex", repository_root: "/repo", config_file: "/tmp/codex/config.toml",
      expected_mcp_tools: 37, mcp_servers: [{ name: "codex-trading", status: "ready", tools: 37 }],
      environment: { tushare: false, longbridge: true }, last_error: null,
    });
    render(<Settings />);
    expect(await screen.findByText("System status")).toBeInTheDocument();
    expect(await screen.findByText("MCP servers · 37 expected tools")).toBeInTheDocument();
    expect(screen.getByText("not configured")).toBeInTheDocument();
    expect(screen.queryByText(/LLM Settings|API key|channel pairing|QVeris/i)).not.toBeInTheDocument();
  });
});
