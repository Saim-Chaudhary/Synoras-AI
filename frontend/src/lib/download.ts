// Downloading a file from the backend. A plain <a href> cannot send the login token, so the file
// is fetched with it and then handed to the browser as a temporary address.

import { ApiError, API_BASE_URL, readError } from "@/lib/api";
import { getToken, sessionEnded } from "@/lib/auth";

export async function downloadFile(path: string, fallbackName: string, body?: unknown): Promise<void> {
  const headers: Record<string, string> = { Authorization: `Bearer ${getToken() ?? ""}` };
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the backend running?");
  }
  if (response.status === 401) sessionEnded();
  if (!response.ok) throw await readError(response);

  // The backend names the file, but the browser may not show that header to us (CORS).
  const named = response.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/)?.[1];
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = named ?? fallbackName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}
