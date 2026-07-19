import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { RunCompleteCard } from "../RunCompleteCard";
import { makeMessage } from "@/tests/helpers/factories";

const apiMock = vi.hoisted(() => ({
  getRun: vi.fn(),
  getRunPine: vi.fn(),
}));

vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("@/components/charts/MiniEquityChart", () => ({
  MiniEquityChart: ({ data }: { data: unknown[] }) => <div data-testid="mini-equity">{data.length} points</div>,
}));

describe("RunCompleteCard", () => {
  beforeEach(() => {
    apiMock.getRun.mockReset();
    apiMock.getRunPine.mockReset();
    apiMock.getRun.mockResolvedValue({
      status: "success",
      run_id: "run-42",
      equity_curve: [
        { time: "2026-01-01", equity: 100, drawdown: 0 },
        { time: "2026-01-02", equity: 112, drawdown: 0 },
      ],
    });
    apiMock.getRunPine.mockResolvedValue({ exists: false, content: null });
  });

  it("links the proven run and hydrates its equity curve from the runs API", async () => {
    const msg = makeMessage({
      type: "run_complete",
      runId: "run-42",
      metrics: { total_return: 0.12, sharpe: 1.5 },
    });

    render(<RunCompleteCard msg={msg} />, { wrapper: MemoryRouter });

    expect(screen.getByRole("link", { name: /Full Report/ })).toHaveAttribute("href", "/runs/run-42");
    expect(screen.getByText("+12.00%")).toBeInTheDocument();
    expect(await screen.findByTestId("mini-equity")).toHaveTextContent("2 points");
    await waitFor(() => expect(apiMock.getRunPine).toHaveBeenCalledWith("run-42"));
    expect(screen.queryByRole("button", { name: "Pine Script" })).not.toBeInTheDocument();
  });
});
