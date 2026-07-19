import { render, screen, waitFor } from "@testing-library/react";
import { Compare } from "../Compare";

const apiMock = vi.hoisted(() => ({ listRuns: vi.fn(), getRun: vi.fn() }));
const chartMock = vi.hoisted(() => ({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn(), group: "" }));

vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("@/lib/echarts", () => ({
  CHART_GROUP: "tests",
  connectCharts: vi.fn(),
  echarts: { init: vi.fn(() => chartMock) },
}));

describe("Compare runs", () => {
  it("loads two persisted runs and compares metrics and equity curves", async () => {
    apiMock.listRuns.mockResolvedValue([
      { run_id: "new", status: "success", created_at: "2026-01-02", prompt: "Momentum" },
      { run_id: "base", status: "success", created_at: "2026-01-01", prompt: "Baseline" },
    ]);
    apiMock.getRun.mockImplementation((id: string) => Promise.resolve({
      run_id: id,
      metrics: { total_return: id === "new" ? 0.2 : 0.1, sharpe: id === "new" ? 2 : 1 },
      equity_curve: [{ time: "2026-01-01", equity: id === "new" ? 120 : 110 }],
    }));

    render(<Compare />);

    expect(await screen.findByText("Strategy Comparison")).toBeInTheDocument();
    await waitFor(() => expect(apiMock.getRun).toHaveBeenCalledWith("base"));
    await waitFor(() => expect(apiMock.getRun).toHaveBeenCalledWith("new"));
    expect(await screen.findByText("10.00%")).toBeInTheDocument();
    expect(screen.getByText("20.00%")).toBeInTheDocument();
    expect(screen.getByText("+10.00%")).toBeInTheDocument();
    await waitFor(() => expect(chartMock.setOption).toHaveBeenCalled());
  });
});
