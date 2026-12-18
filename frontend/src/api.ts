/* Client HTTP du front : toutes les requêtes passent par la gateway (/api, proxifiée par Vite). */

const TOKEN_KEY = "vestia.token";
export const UNAUTHORIZED_EVENT = "vestia:unauthorized";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

/** Extrait un message lisible des formats d'erreur des services (FastAPI, Spring, nginx). */
function errorMessage(status: number, body: unknown): string {
  if (body && typeof body === "object") {
    const data = body as Record<string, unknown>;
    if (data.fields && typeof data.fields === "object") {
      const fields = Object.values(data.fields as Record<string, unknown>).filter(
        (value): value is string => typeof value === "string",
      );
      if (fields.length) return fields.join(" ");
    }
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) {
      const messages = data.detail
        .map((item) => (item && typeof item === "object" ? (item as { msg?: unknown }).msg : null))
        .filter((message): message is string => typeof message === "string");
      if (messages.length) return messages.join(" ");
    }
    if (typeof data.message === "string") return data.message;
    if (typeof data.error === "string") return data.error;
  }
  if (status === 401) return "Your session has expired. Please sign in again.";
  if (status === 403) return "You do not have access to this action.";
  if (status === 404) return "Not found.";
  if (status >= 500) return "The service is temporarily unavailable. Please try again.";
  return `Request failed (${status}).`;
}

type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  /** Joindre le JWT de la session (par défaut : oui s'il existe) */
  auth?: boolean;
};

export async function api<T = unknown>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, auth = true } = options;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = auth ? getToken() : null;
  if (token) headers.Authorization = `Bearer ${token}`;

  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Network error: the server cannot be reached.");
  }

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!response.ok) {
    // Jeton expiré ou révoqué : la session est fermée partout dans l'application
    if (response.status === 401 && token) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    throw new ApiError(response.status, errorMessage(response.status, data));
  }
  return data as T;
}
