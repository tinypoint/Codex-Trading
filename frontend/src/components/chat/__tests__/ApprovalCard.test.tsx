import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApprovalCard } from "../ApprovalCard";
import type { PendingApproval } from "@/lib/api";

const approval: PendingApproval = {
  approval_id: "opaque-token",
  thread_id: "thread-1",
  turn_id: "turn-1",
  kind: "command",
  details: { reason: "Needs network access", command: "uv run pytest", cwd: "." },
  created_at: "2026-07-19T00:00:00Z",
  expires_at: "2026-07-19T00:05:00Z",
};

describe("ApprovalCard", () => {
  it("renders sanitized details and submits an accept decision", async () => {
    const user = userEvent.setup();
    const onDecision = vi.fn().mockResolvedValue(undefined);
    render(<ApprovalCard approval={approval} onDecision={onDecision} />);

    expect(screen.getByText("uv run pytest")).toBeInTheDocument();
    expect(screen.getByText("cwd: .")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Accept" }));
    expect(onDecision).toHaveBeenCalledWith("opaque-token", "accept");
  });

  it("shows an error and allows retry when the decision fails", async () => {
    const user = userEvent.setup();
    const onDecision = vi.fn().mockRejectedValue(new Error("Approval expired"));
    render(<ApprovalCard approval={approval} onDecision={onDecision} />);

    await user.click(screen.getByRole("button", { name: "Decline" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Approval expired");
    expect(screen.getByRole("button", { name: "Accept" })).toBeEnabled();
  });

  it("renders a settled decision without action buttons", () => {
    render(<ApprovalCard approval={{ ...approval, kind: "file_change" }} resolution="decline" onDecision={vi.fn()} />);
    expect(screen.getByText("Apply file changes?")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Accept" })).not.toBeInTheDocument();
  });
});
