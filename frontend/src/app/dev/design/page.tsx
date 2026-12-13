// A development-only page that shows the design tokens and base controls: /dev/design
// (decisions A61). In a production build it answers 404.

import { readFile } from "node:fs/promises";
import path from "node:path";

import { notFound } from "next/navigation";

import DesignPreview from "@/components/dev/design-preview";

import { contrastReport } from "../../../../scripts/contrast.mjs";

export default async function DesignPage() {
  if (process.env.NODE_ENV === "production") notFound();

  const css = await readFile(path.join(process.cwd(), "src/app/globals.css"), "utf8");
  return <DesignPreview report={contrastReport(css)} />;
}
