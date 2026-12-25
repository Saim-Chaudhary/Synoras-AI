// Repairs what models write inside table cells (decisions A105).
//
// A Markdown table cell cannot hold a code block, so a model that wants one writes
// "```bash<br>mkdir x<br>```" or "bash<br>mkdir x". We never run raw HTML; instead this small
// remark plugin changes the parsed tree:
//   * a literal <br> (in text or inline code) becomes a real line break;
//   * a cell or inline code that starts with a language name on its own line becomes a small code
//     block that shows the name as a tag.
//
// No imports on purpose, so scripts/check-markdown.mjs can run it with plain Node.

type Node = {
  type: string;
  value?: string;
  children?: Node[];
  data?: { hProperties?: Record<string, string>; hChildren?: Node[] };
};

const BR = /<br\s*\/?>/gi;
const ONLY_BR = /^\s*(<br\s*\/?>\s*)+$/i;
const LANGUAGES = "bash|sh|shell|powershell|cmd|python|js|ts|text";
const LABEL_LINE = new RegExp(`^\\s*(${LANGUAGES})[ \\t]*\\n`, "i");
const LABEL_WORD = new RegExp(`^\\s*(${LANGUAGES})\\s*$`, "i");

function codeBlock(value: string, language: string): Node {
  // drop empty lines at the start and end, keep each command on its own line
  const text = value.replace(/^\s*\n/, "").replace(/\s+$/, "");
  // hChildren: the Markdown converter would otherwise turn the newlines of inline code into spaces
  return {
    type: "inlineCode",
    value: text,
    data: { hProperties: { dataBlock: language || "code" }, hChildren: [{ type: "text", value: text }] },
  };
}

// The text of a cell's parts, or null when they hold something that is not plain text or code.
function plainText(nodes: Node[]): string | null {
  let out = "";
  for (const node of nodes) {
    if (node.type === "break") out += "\n";
    else if (node.type === "text" || node.type === "inlineCode") out += node.value ?? "";
    else return null;
  }
  return out;
}

function repair(node: Node): Node[] {
  if (node.type === "html" && ONLY_BR.test(node.value ?? "")) {
    return (node.value!.match(BR) ?? []).map(() => ({ type: "break" }));
  }
  if (node.type === "text" && node.value && BR.test(node.value)) {
    BR.lastIndex = 0;
    return node.value.split(BR).flatMap((part, index) => [
      ...(index ? [{ type: "break" }] : []),
      ...(part ? [{ type: "text", value: part }] : []),
    ]);
  }
  BR.lastIndex = 0;
  if (node.type === "inlineCode") {
    const value = (node.value ?? "").replace(BR, "\n");
    const label = value.match(LABEL_LINE);
    if (label) return [codeBlock(value.slice(label[0].length), label[1].toLowerCase())];
    return [value.includes("\n") ? codeBlock(value, "") : { ...node, value }];
  }
  if (node.children) node.children = node.children.flatMap(repair);
  if (node.type === "tableCell" && node.children && node.children.length > 2) {
    const [first, second, ...rest] = node.children;
    const label = first.type === "text" ? (first.value ?? "").match(LABEL_WORD) : null;
    if (label && second.type === "break") {
      const code = plainText(rest);
      if (code !== null) node.children = [codeBlock(code, label[1].toLowerCase())];
    }
  }
  return [node];
}

export default function remarkCells() {
  return (tree: Node) => {
    repair(tree);
  };
}
