import type { ReactNode } from "react";

import AdminShell from "@/components/admin/admin-shell";

// Wraps /admin and /admin/system: only administrators see them (the server checks every request).
export default function AdminLayout({ children }: { children: ReactNode }) {
  return <AdminShell>{children}</AdminShell>;
}
