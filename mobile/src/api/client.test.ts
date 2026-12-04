import { ApiError, NetworkError, fetchCatalogue } from "./client";

const realFetch = global.fetch;
afterEach(() => {
  global.fetch = realFetch;
});

describe("fetchCatalogue", () => {
  it("sends If-None-Match and reports unchanged on 304", async () => {
    const fetchMock = jest.fn(async () => new Response(null, { status: 304 }));
    global.fetch = fetchMock as unknown as typeof fetch;
    const result = await fetchCatalogue("guildford", '"rules-3-guildford"');
    expect(result).toEqual({ modified: false });
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect((init.headers as Record<string, string>)["If-None-Match"]).toBe('"rules-3-guildford"');
  });

  it("turns a dropped connection into NetworkError so the caller can fall back to the cache", async () => {
    global.fetch = (async () => {
      throw new TypeError("Network request failed");
    }) as unknown as typeof fetch;
    await expect(fetchCatalogue("guildford", null)).rejects.toBeInstanceOf(NetworkError);
  });

  it("turns a problem response into ApiError with the status", async () => {
    global.fetch = (async () =>
      new Response(JSON.stringify({ type: "x", title: "Region not found", status: 404, detail: null, request_id: "r" }), {
        status: 404,
        headers: { "content-type": "application/problem+json" },
      })) as unknown as typeof fetch;
    await expect(fetchCatalogue("atlantis", null)).rejects.toMatchObject({ status: 404 });
    await expect(fetchCatalogue("atlantis", null)).rejects.toBeInstanceOf(ApiError);
  });
});
