import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

function mockCapabilities(available: boolean) {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        visual_analysis_available: available,
        max_visual_pages: 20,
      }),
    }),
  );
}

beforeEach(() => {
  mockCapabilities(false);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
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

  it("keeps visual analysis opt-in and only enables it when configured", async () => {
    mockCapabilities(true);
    render(<App />);
    fireEvent.click(screen.getByText("Conversion options"));

    const checkbox = await screen.findByRole("checkbox", {
      name: "Interpret diagrams and charts",
    });
    await waitFor(() => expect(checkbox).toBeEnabled());
    expect(checkbox).not.toBeChecked();
    expect(
      screen.getByText(
        /page images and extracted text are sent to the configured endpoint/i,
      ),
    ).toBeInTheDocument();
  });

  it("leaves visual analysis unavailable when no endpoint is configured", async () => {
    render(<App />);
    fireEvent.click(screen.getByText("Conversion options"));

    const checkbox = await screen.findByRole("checkbox", {
      name: "Interpret diagrams and charts",
    });
    expect(checkbox).toBeDisabled();
  });
});
