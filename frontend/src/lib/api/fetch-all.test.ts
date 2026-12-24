import { apiClient } from "./client";
import { FETCH_ALL_PAGE_SIZE, fetchAll } from "./fetch-all";

const rows = (count: number) => Array.from({ length: count }, (_, id) => id);

/** Serveur factice paginé ; `withTotal` publie `X-Total-Count`. */
function serve(count: number, withTotal: boolean, hidden: number[] = []) {
  const all = rows(count);
  return jest.spyOn(apiClient, "get").mockImplementation(async (_url, config) => {
    const { skip, limit } = (config as { params: { skip: number; limit: number } })
      .params;
    return {
      data: all.slice(skip, skip + limit).filter((id) => !hidden.includes(id)),
      headers: withTotal ? { "x-total-count": String(count) } : {},
    } as never;
  });
}

afterEach(() => jest.restoreAllMocks());

it("lit toutes les pages, dans l'ordre", async () => {
  const get = serve(FETCH_ALL_PAGE_SIZE * 6 + 1, true);
  expect(await fetchAll("/x", { role: "client" })).toEqual(rows(FETCH_ALL_PAGE_SIZE * 6 + 1));
  expect(get).toHaveBeenCalledTimes(7);
  expect(get.mock.calls[6][1]).toMatchObject({ params: { role: "client" } });
});

it("ne s'arrête pas sur une page écourtée par une fiche masquée", async () => {
  serve(FETCH_ALL_PAGE_SIZE + 5, true, [3]);
  expect(await fetchAll("/x")).toHaveLength(FETCH_ALL_PAGE_SIZE + 4);
});

it("fonctionne sans total et ne demande qu'une page si elle suffit", async () => {
  const get = serve(FETCH_ALL_PAGE_SIZE + 5, false);
  expect(await fetchAll("/x")).toHaveLength(FETCH_ALL_PAGE_SIZE + 5);
  get.mockClear();
  serve(3, true);
  expect(await fetchAll("/x")).toHaveLength(3);
  expect(get).toHaveBeenCalledTimes(1);
});
