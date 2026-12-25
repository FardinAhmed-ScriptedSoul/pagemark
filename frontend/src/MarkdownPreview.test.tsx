import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import MarkdownPreview from "./MarkdownPreview";

describe("MarkdownPreview", () => {
  it("does not request remote images while rendering extracted Markdown", () => {
    render(
      <MarkdownPreview
        markdown="![private page](https://outside.example/track.png)"
        raw={false}
      />,
    );

    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText("private page")).toBeInTheDocument();
  });

  it("keeps a source view available without enabling raw HTML", () => {
    render(<MarkdownPreview markdown="<script>unsafe</script>" raw />);

    expect(screen.getByText("<script>unsafe</script>")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
