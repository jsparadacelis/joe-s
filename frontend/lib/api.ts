import { getSessionToken } from "@/lib/auth-token";

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";
const NETWORK_MESSAGE = "No se pudo conectar con el servidor. Comprueba tu conexión e inténtalo de nuevo.";
const DEFAULT_BASE_URL = "http://localhost:8000";

export class ApiError extends Error {
  /** HTTP status; 0 means the request never got a response (network failure or CORS). */
  readonly status: number;
  readonly code: string;
  /** Offending field of a validation error (`detail.field`); `undefined` when the API did not name one. */
  readonly field?: string;
  /** Spanish labels of what is missing (`detail.missing`, 422 `incomplete_deliverable`); `undefined` when absent. */
  readonly missing?: string[];

  constructor(status: number, code: string, message: string, field?: string, missing?: string[]) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.field = field;
    this.missing = missing;
  }
}

export type ApiRequestInit = { method?: string; body?: unknown };
export type ApiRequest = <T = unknown>(path: string, init?: ApiRequestInit) => Promise<T>;

/** A file as it came: `contentDisposition` is the raw header (untrusted), `null` when missing. */
export interface DownloadedFile {
  blob: Blob;
  contentDisposition: string | null;
}
export type ApiDownload = (path: string, init?: { signal?: AbortSignal }) => Promise<DownloadedFile>;

/** The only parts of a fetch Response the client relies on; `blob` and `headers` only matter to `download`. */
export interface ResponseLike {
  ok: boolean;
  status: number;
  text(): Promise<string>;
  blob?(): Promise<Blob>;
  headers?: { get(name: string): string | null };
}

export interface ApiClientOptions {
  baseUrl?: string;
  fetch?: (input: string, init?: RequestInit) => Promise<ResponseLike>;
  /** Called on every request (tokens rotate); a non-empty token is sent as `Authorization: Bearer`. */
  getToken?: () => string | null | undefined | Promise<string | null | undefined>;
}

function parseJson(text: string): unknown {
  if (text === "") return undefined;
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

/** Builds an ApiError from a non-2xx response; only `{ detail: { code, message } }` bodies are trusted. */
function errorFromBody(status: number, text: string): ApiError {
  const body = parseJson(text);
  const detail = typeof body === "object" && body !== null ? (body as { detail?: unknown }).detail : undefined;
  if (typeof detail === "object" && detail !== null && !Array.isArray(detail)) {
    const { code, message, field, missing } = detail as { code?: unknown; message?: unknown; field?: unknown; missing?: unknown };
    if (typeof code === "string" && typeof message === "string") {
      const labels = Array.isArray(missing) && missing.every((m) => typeof m === "string") ? (missing as string[]) : undefined;
      return new ApiError(status, code, message, typeof field === "string" ? field : undefined, labels);
    }
  }
  return new ApiError(status, "unexpected_error", UNEXPECTED_MESSAGE);
}

export function createApiClient(options: ApiClientOptions = {}): { request: ApiRequest; download: ApiDownload } {
  const baseUrl = (options.baseUrl ?? process.env.NEXT_PUBLIC_API_URL ?? DEFAULT_BASE_URL).replace(/\/+$/, "");

  /** Sends a request with the session token and gives back only successful responses; the rest is an ApiError. */
  async function send(path: string, init: ApiRequestInit & { signal?: AbortSignal }): Promise<ResponseLike> {
    const doFetch = options.fetch ?? ((input: string, requestInit?: RequestInit) => globalThis.fetch(input, requestInit));
    const requestInit: RequestInit = { method: init.method ?? "GET" };
    if (init.signal) requestInit.signal = init.signal;
    const headers: Record<string, string> = {};
    if (init.body !== undefined) {
      requestInit.body = JSON.stringify(init.body);
      headers["Content-Type"] = "application/json";
    }
    if (options.getToken) {
      let token: string | null | undefined;
      try {
        token = await options.getToken();
      } catch {
        // Never fall back to an unauthenticated request when the session cannot be read.
        throw new ApiError(0, "network_error", NETWORK_MESSAGE);
      }
      if (token) headers.Authorization = `Bearer ${token}`;
    }
    if (Object.keys(headers).length > 0) requestInit.headers = headers;

    let response: ResponseLike;
    try {
      response = await doFetch(`${baseUrl}${path}`, requestInit);
    } catch {
      throw new ApiError(0, "network_error", NETWORK_MESSAGE);
    }

    if (!response.ok) throw errorFromBody(response.status, await response.text());
    return response;
  }

  const request: ApiRequest = async <T = unknown>(path: string, init: ApiRequestInit = {}): Promise<T> => {
    const response = await send(path, init);
    if (response.status === 204) return undefined as T;
    return parseJson(await response.text()) as T;
  };

  const download: ApiDownload = async (path, init = {}) => {
    const response = await send(path, { signal: init.signal });
    if (!response.blob) throw new ApiError(response.status, "unexpected_error", UNEXPECTED_MESSAGE);
    try {
      return { blob: await response.blob(), contentDisposition: response.headers?.get("Content-Disposition") ?? null };
    } catch {
      // The connection was lost halfway through the body.
      throw new ApiError(0, "network_error", NETWORK_MESSAGE);
    }
  };

  return { request, download };
}

/**
 * Default client. In `dev` mode it sends no token; in `supabase` mode the token comes from the
 * session cookies (server) or the browser session (client), see `@/lib/auth-token`.
 */
export const { request, download } = createApiClient({ getToken: getSessionToken });
