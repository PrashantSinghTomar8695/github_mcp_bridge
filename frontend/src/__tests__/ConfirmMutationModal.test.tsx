import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ConfirmMutationModal } from "../components/safety/ConfirmMutationModal";

describe("ConfirmMutationModal", () => {
  it("keeps confirm disabled until the explicit confirmation checkbox is checked", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();

    render(
      <ConfirmMutationModal
        open={true}
        title="Confirm Public README Commit"
        warning="Public change warning"
        confirmLabel="Commit Now"
        isSubmitting={false}
        onClose={vi.fn()}
        onConfirm={onConfirm}
      >
        <div>Diff content preview</div>
      </ConfirmMutationModal>,
    );

    const button = screen.getByRole("button", { name: "Commit Now" });
    expect(button).toBeDisabled();

    const checkbox = screen.getByRole("checkbox");
    await user.click(checkbox);
    expect(button).toBeEnabled();

    await user.click(button);
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });
});
