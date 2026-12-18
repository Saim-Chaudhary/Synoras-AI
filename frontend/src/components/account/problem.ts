import { ApiError } from "@/lib/api";

// A sentence for the person when a call to the backend failed.
export function problemText(error: unknown): string {
  if (!(error instanceof ApiError)) return "Something went wrong. Please try again.";
  if (error.status === 423) return "Too many wrong passwords. For safety this is locked for 15 minutes. Please try again later.";
  if (error.status === 0) return error.message;
  if (error.status === 422 && Object.values(error.fields).length > 0) return Object.values(error.fields)[0];
  return error.message || "Something went wrong. Please try again.";
}
