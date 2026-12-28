// Draws a chat answer written in Markdown, using react-markdown with remark-gfm (tables,
// strikethrough, task lists). Both libraries are allowed exceptions to rule A17 (decisions A24).
//
// react-markdown never uses dangerouslySetInnerHTML: it builds normal React elements, and raw
// HTML written by a model is shown as plain text, so it cannot run code in the page. Links are
// limited to safe protocols by its default url handling.
//
// The `components` below only add our styling (token colors, no hex codes) and the copy button
// on code blocks.

import type { ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import remarkCells from "@/lib/remark-cells";

import CopyButton from "./copy-button";

// The parts of the parsed tree that we read (react-markdown gives it to us as `node`).
type TreeNode = {
  type?: string;
  value?: string;
  tagName?: string;
  properties?: { className?: string[]; dataBlock?: string };
  children?: TreeNode[];
};

function textOf(node: TreeNode): string {
  if (node.type === "text") return node.value ?? "";
  return (node.children ?? []).map(textOf).join("");
}

// A fenced code block arrives as <pre><code class="language-python">...</code></pre>.
function CodeBlock({ node }: { node?: TreeNode }) {
  const code = node?.children?.find((child) => child.tagName === "code");
  const text = code ? textOf(code).replace(/\n$/, "") : "";
  const language = code?.properties?.className?.find((name) => name.startsWith("language-"))?.slice(9);
  return (
    <div className="overflow-hidden rounded-code border border-line bg-sidebar font-sans">
      <div className="flex items-center justify-between border-b border-line px-3 py-0.5">
        <span className="text-xs text-ink-muted">{language || "code"}</span>
        <CopyButton text={text} label="Copy code" />
      </div>
      {/* a wide line scrolls sideways, so the keyboard must be able to reach it */}
      <pre tabIndex={0} aria-label="Code" className="overflow-x-auto p-3 font-mono text-[13px] leading-5 text-ink">
        <code>{text}</code>
      </pre>
    </div>
  );
}

// One real heading element per level (h1 to h6), drawn in token colors.
const HEADING_CLASS = {
  h1: "text-2xl font-semibold",
  h2: "text-xl font-semibold",
  h3: "text-lg font-semibold",
  h4: "text-base font-semibold",
  h5: "text-base font-medium",
  h6: "text-sm font-medium",
} as const;

const heading = (Tag: keyof typeof HEADING_CLASS) =>
  function Heading({ children }: { children?: ReactNode }) {
    return <Tag className={`${HEADING_CLASS[Tag]} text-ink`}>{children}</Tag>;
  };

// "[2]" becomes a link to #cite-2, but only for numbers that have a source, and never in code.
const CODE = /(```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)|`[^`\n]*`)/;

function linkCitations(text: string, numbers: number[]): string {
  return text
    .split(CODE)
    .map((part, index) =>
      index % 2
        ? part
        : part.replace(/\[(\d+)\](?!\()/g, (found, number) =>
            numbers.includes(Number(number)) ? `[\\[${number}\\]](#cite-${number})` : found,
          ),
    )
    .join("");
}

// Prose (paragraphs, lists, quotes) is set in the reply font; tables, code and headings are not.
const COMPONENTS: Components = {
  pre: ({ node }) => <CodeBlock node={node as TreeNode | undefined} />,
  code: ({ node, children }) => {
    // a code block that was written inside a table cell (lib/remark-cells.ts)
    const block = (node as TreeNode | undefined)?.properties?.dataBlock;
    if (block) {
      return (
        <span className="md-cell-code">
          {block !== "code" && <span className="md-cell-lang">{block}</span>}
          <code>{children}</code>
        </span>
      );
    }
    return <code className="md-code">{children}</code>;
  },
  // An image in an answer is never loaded. Loading it would call the address inside it, and text
  // in a hostile document can make the model put private data into that address (BUG-01).
  img: ({ src, alt }) => (
    <span className="text-ink-muted">
      [Image not loaded{alt ? `: ${alt}` : ""}
      {typeof src === "string" && src ? ` (${src})` : ""}]
    </span>
  ),
  h1: heading("h1"),
  h2: heading("h2"),
  h3: heading("h3"),
  h4: heading("h4"),
  h5: heading("h5"),
  h6: heading("h6"),
  ul: ({ children }) => <ul className="list-disc space-y-1 pl-6">{children}</ul>,
  ol: ({ children }) => <ol className="list-decimal space-y-1 pl-6">{children}</ol>,
  blockquote: ({ children }) => (
    <blockquote className="space-y-4 border-l-2 border-line pl-4 text-ink-muted">{children}</blockquote>
  ),
  hr: () => <hr className="border-line" />,
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-accent underline underline-offset-2">
      {children}
    </a>
  ),
  // cells wrap, so only a truly wide table scrolls (and the keyboard can reach it)
  table: ({ children }) => (
    <div tabIndex={0} role="region" aria-label="Table" className="overflow-x-auto rounded-control">
      <table className="md-table">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="md-th">{children}</th>,
  td: ({ children }) => <td className="md-td">{children}</td>,
};

const PLUGINS = [remarkGfm, remarkCells];

type Props = {
  text: string;
  citations?: number[]; // source numbers that can be opened
  onCite?: (number: number) => void;
};

export default function Markdown({ text, citations = [], onCite }: Props) {
  const components: Components = {
    ...COMPONENTS,
    a: ({ href, children }) =>
      href?.startsWith("#cite-") && onCite ? (
        <button
          type="button"
          onClick={() => onCite(Number(href.slice(6)))}
          className="relative rounded-control px-0.5 font-medium text-accent underline underline-offset-2 after:absolute after:-inset-x-2 after:-inset-y-1.5"
        >
          {children}
        </button>
      ) : (
        <a href={href} target="_blank" rel="noopener noreferrer" className="text-accent underline underline-offset-2">
          {children}
        </a>
      ),
  };
  return (
    <div className="space-y-4 break-words">
      <ReactMarkdown remarkPlugins={PLUGINS} components={components}>
        {citations.length ? linkCitations(text, citations) : text}
      </ReactMarkdown>
    </div>
  );
}
