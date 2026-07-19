import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Runtime } from "../Runtime";

const apiMock = vi.hoisted(() => ({
  getTradingProfiles: vi.fn(),
  selectTradingProfile: vi.fn(),
  checkTradingProfile: vi.fn(),
  getTradingAccount: vi.fn(),
  getTradingPositions: vi.fn(),
  getTradingOrders: vi.fn(),
  getTradingQuote: vi.fn(),
  getTradingHistory: vi.fn(),
}));

vi.mock("@/lib/api", () => ({ api: apiMock }));

describe("Runtime read-only workbench", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMock.getTradingProfiles.mockResolvedValue({
      status: "ok",
      selected_profile: "paper",
      profiles: [{
        id: "paper", connector: "paper", label: "Paper", environment: "paper",
        transport: "local", capabilities: ["account.read"], readonly: true, selected: true,
      }],
    });
    apiMock.selectTradingProfile.mockResolvedValue({ status: "ok" });
    apiMock.getTradingAccount.mockResolvedValue({ status: "ok", currency: "USD", equity: 1234 });
  });

  it("loads profiles and only presents read operations", async () => {
    render(<Runtime />);
    expect(await screen.findByText("Trading data workbench")).toBeInTheDocument();
    expect(await screen.findByRole("option", { name: /Paper.*read-only/ })).toBeInTheDocument();
    expect(screen.queryByText(/authorize|start runner|halt|mandate/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /place|submit|cancel order/i })).not.toBeInTheDocument();
  });

  it("renders a redacted account response through the read-only API", async () => {
    render(<Runtime />);
    await screen.findByRole("option", { name: /Paper.*read-only/ });
    fireEvent.click(screen.getByRole("button", { name: "account" }));
    await waitFor(() => expect(apiMock.getTradingAccount).toHaveBeenCalledWith("paper"));
    expect(await screen.findByText(/"equity": 1234/)).toBeInTheDocument();
  });

  it("passes the symbol to quote inspection", async () => {
    apiMock.getTradingQuote.mockResolvedValue({ status: "error", error: "SDK unavailable" });
    render(<Runtime />);
    await screen.findByRole("option", { name: /Paper.*read-only/ });
    fireEvent.change(screen.getByLabelText("Symbol for quote/history"), { target: { value: "700.HK" } });
    fireEvent.click(screen.getByRole("button", { name: "quote" }));
    await waitFor(() => expect(apiMock.getTradingQuote).toHaveBeenCalledWith("paper", "700.HK"));
    expect(await screen.findByText(/SDK unavailable/)).toBeInTheDocument();
  });
});
