/// <reference types="@testing-library/jest-dom/vitest" />
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { ConfirmDialog } from "../ui/ConfirmDialog";
import { Toast } from "../ui/Toast";
import { tokens } from "../ui/tokens";

const t = tokens("dark");

test("ConfirmDialog calls onConfirm only after confirm click", () => {
  const onConfirm = vi.fn();
  render(<ConfirmDialog t={t} open title="Force off dc01?" onConfirm={onConfirm} onCancel={() => {}} />);
  expect(onConfirm).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText("Confirm"));
  expect(onConfirm).toHaveBeenCalledOnce();
});

test("Toast renders bulk-power failures and dismisses", () => {
  const dismiss = vi.fn();
  const L = { failures: [{ id: "m1", error: "boom" }], dismissFailures: dismiss } as any;
  render(<Toast L={L} t={t} />);
  expect(screen.getByText(/boom/)).toBeInTheDocument();
  fireEvent.click(screen.getByLabelText("dismiss"));
  expect(dismiss).toHaveBeenCalledOnce();
});
