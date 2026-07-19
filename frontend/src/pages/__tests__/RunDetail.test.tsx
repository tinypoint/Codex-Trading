import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { RunDetail } from "../RunDetail";

const apiMock = vi.hoisted(() => ({
  getRun: vi.fn(),
  getRunCode: vi.fn(),
}));

vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("@/components/charts/CandlestickChart", () => ({
  CandlestickChart: ({ data }: { data: unknown[] }) => <div data-testid="candles">{data.length} bars</div>,
}));
vi.mock("@/components/charts/EquityChart", () => ({
  EquityChart: ({ data }: { data: unknown[] }) => <div data-testid="equity">{data.length} points</div>,
}));
vi.mock("@/components/charts/ValidationPanel", () => ({
  ValidationPanel: () => <div>validation payload</div>,
}));

const summaryRun = {
  status: "success",
  run_id: "run-42",
  prompt: "AAPL moving average backtest",
  metrics: { total_return: 0.12, sharpe: 1.5, trade_count: 1 },
  chart_symbols: ["AAPL"],
  equity_curve: [
    { time: "2026-01-01", equity: 100, drawdown: 0 },
    { time: "2026-01-02", equity: 112, drawdown: 0 },
  ],
  trade_log: [
    { time: "2026-01-02", code: "AAPL", side: "BUY", price: "101", qty: "2", reason: "signal" },
  ],
};

const chartRun = {
  ...summaryRun,
  price_series: {
    AAPL: [
      { time: "2026-01-02", open: 100, high: 102, low: 99, close: 101, volume: 1000 },
    ],
  },
  indicator_series: { AAPL: { ma5: [{ time: "2026-01-02", value: 100.5 }] } },
  trade_markers: [{ time: "2026-01-02", code: "AAPL", side: "BUY", price: 101 }],
};

describe("RunDetail page", () => {
  beforeEach(() => {
    apiMock.getRun.mockReset();
    apiMock.getRunCode.mockReset();
    apiMock.getRun.mockImplementation((_id: string, params?: Record<string, string>) =>
      Promise.resolve(params?.chart_symbol ? chartRun : summaryRun),
    );
    apiMock.getRunCode.mockResolvedValue({ "strategy.py": "def signal():\n    return True" });
  });

  it("loads the summary and selected chart, then exposes trades and source code", async () => {
    const { container } = render(
      <MemoryRouter initialEntries={["/runs/run-42"]}>
        <Routes>
          <Route path="/runs/:runId" element={<RunDetail />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("run-42")).toBeInTheDocument();
    expect(apiMock.getRun).toHaveBeenCalledWith("run-42", { chart_payload: "summary" });
    await waitFor(() => expect(apiMock.getRun).toHaveBeenCalledWith("run-42", { chart_symbol: "AAPL" }));
    expect(await screen.findByTestId("candles")).toHaveTextContent("1 bars");
    expect(screen.getByTestId("equity")).toHaveTextContent("2 points");
    expect(screen.getByText("+12.00%")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Trades" }));
    expect(screen.getByText("signal")).toBeInTheDocument();
    expect(screen.getByText("101")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Code" }));
    expect(screen.getByText("strategy.py")).toBeInTheDocument();
    expect(container.querySelector("code")).toHaveTextContent("def signal():");
  });
});
