import type {
  ApiErrorEnvelope,
  PublicConfigSnapshot,
  SessionBootstrapResponse,
} from "./types";

export class ApiError extends Error {
  code: string;
  status: number;
  details?: Record<string, unknown>;
  recovery?: string | null;
  requestId?: string | null;

  constructor(
    message: string,
    opts: {
      code: string;
      status: number;
      details?: Record<string, unknown>;
      recovery?: string | null;
      requestId?: string | null;
    },
  ) {
    super(message);
    this.name = "ApiError";
    this.code = opts.code;
    this.status = opts.status;
    this.details = opts.details;
    this.recovery = opts.recovery;
    this.requestId = opts.requestId;
  }
}

let cachedCsrfToken: string | null = null;
let bootstrapPromise: Promise<SessionBootstrapResponse> | null = null;

export function resetCsrfCache(): void {
  cachedCsrfToken = null;
  bootstrapPromise = null;
}

export async function bootstrapSession(force = false): Promise<SessionBootstrapResponse> {
  if (!force && bootstrapPromise) {
    return bootstrapPromise;
  }
  bootstrapPromise = (async () => {
    const res = await fetch("/api/v1/session/bootstrap", {
      method: "GET",
      headers: { Accept: "application/json" },
    });
    if (!res.ok) {
      throw await parseError(res);
    }
    const data = (await res.json()) as SessionBootstrapResponse;
    cachedCsrfToken = data.csrf_token;
    return data;
  })();
  try {
    return await bootstrapPromise;
  } finally {
    // Only deduplicate concurrent in-flight requests so React Query invalidation fetches fresh settings.
    bootstrapPromise = null;
  }
}

async function parseError(res: Response): Promise<ApiError> {
  try {
    const data = (await res.json()) as ApiErrorEnvelope;
    if (data && data.error) {
      return new ApiError(data.error.message || `HTTP ${res.status}`, {
        code: data.error.code || "HTTP_ERROR",
        status: res.status,
        details: data.error.details,
        recovery: data.error.recovery,
        requestId: data.error.request_id,
      });
    }
  } catch {
    // Fallback below
  }
  return new ApiError(`Request failed with HTTP ${res.status}`, {
    code: "HTTP_ERROR",
    status: res.status,
  });
}

export async function apiRequest<T>(
  path: string,
  options: {
    method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
    body?: unknown;
  } = {},
): Promise<T> {
  const method = options.method ?? "GET";
  const isMutating = method !== "GET";

  if (isMutating && !cachedCsrfToken) {
    await bootstrapSession();
  }

  const doFetch = async (): Promise<Response> => {
    const headers: Record<string, string> = {
      Accept: "application/json",
    };
    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
    }
    if (isMutating && cachedCsrfToken) {
      headers["X-Bridge-CSRF"] = cachedCsrfToken;
    }
    return fetch(`/api/v1${path}`, {
      method,
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    });
  };

  let res = await doFetch();

  // Retry once if the server restarted and rotated its in-memory CSRF token
  if (isMutating && res.status === 403) {
    const cloned = res.clone();
    try {
      const errJson = (await cloned.json()) as ApiErrorEnvelope;
      if (errJson?.error?.code === "CSRF_TOKEN_INVALID") {
        await bootstrapSession(true);
        res = await doFetch();
      }
    } catch {
      // Ignore parse failure
    }
  }

  if (!res.ok) {
    throw await parseError(res);
  }
  return (await res.json()) as T;
}

export async function updateRuntimeSettings(payload: {
  github_default_repo?: string;
  allowed_repo_roots?: string[];
  context_max_files?: number;
  session_github_token?: string;
  clear_session_token?: boolean;
  persist_to_env?: boolean;
}): Promise<PublicConfigSnapshot> {
  return apiRequest<PublicConfigSnapshot>("/settings", {
    method: "PATCH",
    body: payload,
  });
}
