/** RGB-44 · file name from `Content-Disposition` and saving a blob. */
import { safeFileName, saveBlob } from "@/lib/downloads";

const FALLBACK = "rgb-study.json";

describe("safeFileName", () => {
  it.each([
    ['attachment; filename="rgb-study-2026-12-24.json"', "rgb-study-2026-12-24.json"],
    ["attachment; filename=rgb-study-2026-12-24.json", "rgb-study-2026-12-24.json"],
    ['ATTACHMENT; FileName = "a.JSON"; size=3', "a.JSON"],
  ])("takes the name of %s", (header, expected) => {
    expect(safeFileName(header, FALLBACK)).toBe(expected);
  });

  it.each([null, "", "attachment", 'attachment; filename=""', "attachment; filename*=UTF-8''other.json"])(
    "uses the default name for %p",
    (header) => {
      expect(safeFileName(header, FALLBACK)).toBe(FALLBACK);
    },
  );

  it.each([
    ['attachment; filename="../../etc/evil.json"', "evil.json"],
    ['attachment; filename="..\\..\\evil.json"', "evil.json"],
    ['attachment; filename="C:\\temp\\evil.json"', "evil.json"],
    ['attachment; filename="..%2Fevil.json"', "_2Fevil.json"],
    ['attachment; filename=".hidden.json"', "hidden.json"],
    ['attachment; filename="a\\"b.json"', "a_b.json"],
    ['attachment; filename="a<b>\u202e\n.json"', "a_b___.json"],
  ])("cleans %j", (header, expected) => {
    expect(safeFileName(header, FALLBACK)).toBe(expected);
  });

  it.each([
    'attachment; filename="evil.exe"',
    'attachment; filename="study.json.exe"',
    'attachment; filename="evil.json/"',
    'attachment; filename=".json"',
    `attachment; filename="${"a".repeat(300)}.json"`,
  ])("refuses a name that is not the expected kind of file", (header) => {
    expect(safeFileName(header, FALLBACK)).toBe(FALLBACK);
  });

  it("cleans the default name too", () => {
    expect(safeFileName(null, "rgb-sheet-PRY/../1.pdf")).toBe("rgb-sheet-PRY_.._1.pdf");
  });
});

describe("saveBlob", () => {
  beforeEach(() => {
    jest.useFakeTimers();
    URL.createObjectURL = jest.fn(() => "blob:test");
    URL.revokeObjectURL = jest.fn();
  });
  afterEach(() => {
    jest.useRealTimers();
    jest.restoreAllMocks();
  });

  it("clicks a download link once, removes it and releases the URL afterwards", () => {
    const clicked: { href: string; download: string }[] = [];
    jest.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicked.push({ href: this.href, download: this.download });
    });
    const blob = new Blob(["x"]);
    saveBlob(blob, "a.json");
    expect(URL.createObjectURL).toHaveBeenCalledWith(blob);
    expect(clicked).toEqual([{ href: "blob:test", download: "a.json" }]);
    expect(document.querySelector("a")).toBeNull();
    expect(URL.revokeObjectURL).not.toHaveBeenCalled();
    jest.runAllTimers();
    expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:test");
  });

  it("releases the URL even if the click throws", () => {
    jest.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(() => saveBlob(new Blob(["x"]), "a.json")).toThrow("blocked");
    jest.runAllTimers();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:test");
    expect(document.querySelector("a")).toBeNull();
  });
});
