import { apiUrl } from "./api-base";

/** Non-2xx backend response; `message` is the text to show the user. */
export class ApiError extends Error {
  status: number;
  constructor(status: number, detail: string) {
    super(status === 503 ? `Bridge not connected — ${detail}` : detail);
    this.status = status;
  }
}

export async function mapApi<T>(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(apiUrl(path), {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("Backend unreachable — is the stack running?");
  }
  if (!res.ok) {
    const j = await res.json().catch(() => null);
    const d = j?.detail;
    throw new ApiError(
      res.status,
      typeof d === "string" ? d : d ? JSON.stringify(d) : `HTTP ${res.status}`,
    );
  }
  return (await res.json()) as T;
}

export interface PropInfo {
  id: string;
  name: string;
  category: string;
  description: string;
  parts: unknown[];
  recolorable: boolean;
}

export interface PropsResponse {
  props: PropInfo[];
  errors: unknown[];
  categories: string[];
}
