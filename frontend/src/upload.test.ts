import { afterEach, describe, expect, it, vi } from "vitest";
import { uploadFile } from "./upload";

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe("resumable upload", () => {
  it("skips chunks already acknowledged by the server", async () => {
    const file = new File(["abcdefgh"], "report.pdf", { lastModified: 123 });
    sessionStorage.setItem(
      `pagemark.upload:${file.name}:${file.size}:${file.lastModified}`,
      "upload-1",
    );
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            upload_id: "upload-1",
            status: "receiving",
            chunk_size: 4,
            chunk_count: 2,
            received_chunks: [0],
          }),
          { headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ received: 1 }), {
          headers: { "Content-Type": "application/json" },
        }),
      );
    vi.stubGlobal("fetch", fetchMock);
    const progress: number[] = [];

    await expect(uploadFile(file, (sent) => progress.push(sent))).resolves.toBe(
      "upload-1",
    );

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[1][0]).toBe(
      "/api/v1/uploads/upload-1/chunks/1",
    );
    const chunk = fetchMock.mock.calls[1][1]?.body;
    expect(chunk).toBeInstanceOf(Blob);
    if (chunk instanceof Blob) expect(await chunk.text()).toBe("efgh");
    expect(progress).toEqual([4, 8]);
  });
});
