/** RGB-44 · turning a downloaded file into a file on the person's computer. */

const MAX_NAME_LENGTH = 120;
/** Some browsers read the blob after the click has returned, so its URL lives a little longer. */
const RELEASE_AFTER_MS = 10_000;

const clean = (name: string) => name.replace(/[^A-Za-z0-9._-]/g, "_");
const extensionOf = (name: string) => /\.[A-Za-z0-9]+$/.exec(name)?.[0].toLowerCase();

/** The raw `filename` parameter of the header (quoted or not); `filename*` is not something our API sends. */
function nameFromHeader(header: string): string | undefined {
  const match = /(?:^|;)\s*filename\s*=\s*(?:"((?:[^"\\]|\\[^])*)"|([^;\s"]+))/i.exec(header);
  return match?.[1]?.replace(/\\"/g, '"') ?? match?.[2];
}

/**
 * File name for a download: the one in `Content-Disposition` without folders, in plain ASCII and only if it keeps the
 * extension of `fallback`; otherwise `fallback`.
 */
export function safeFileName(contentDisposition: string | null, fallback: string): string {
  const safeFallback = clean(fallback);
  const received = contentDisposition ? nameFromHeader(contentDisposition) : undefined;
  const lastPart = received?.split(/[\\/]/).pop() ?? "";
  const name = clean(lastPart).replace(/^\.+/, "");
  const valid = name.length <= MAX_NAME_LENGTH && extensionOf(name) === extensionOf(safeFallback);
  return valid ? name : safeFallback;
}

/** Hands a blob to the browser as a download and releases its URL afterwards. */
export function saveBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.append(link);
  try {
    link.click();
  } finally {
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), RELEASE_AFTER_MS);
  }
}
