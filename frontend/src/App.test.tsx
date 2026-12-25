import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("upload screen", () => {
  it("starts with conversion disabled and reports a non-PDF selection", () => {
    render(<App />);
    expect(
      screen.getByRole("button", { name: /generate markdown/i }),
    ).toBeDisabled();

    const input = screen.getByLabelText(
      "Choose a PDF file",
    ) as HTMLInputElement;
    const file = new File(["not a pdf"], "notes.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [file] } });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Choose a PDF document",
    );
  });

  it("accepts a PDF file and enables conversion", () => {
    render(<App />);
    const input = screen.getByLabelText(
      "Choose a PDF file",
    ) as HTMLInputElement;
    const file = new File(["%PDF-1.7"], "report.pdf", {
      type: "application/pdf",
    });
    fireEvent.change(input, { target: { files: [file] } });

    expect(screen.getByText("report.pdf")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /generate markdown/i }),
    ).toBeEnabled();
  });
});
