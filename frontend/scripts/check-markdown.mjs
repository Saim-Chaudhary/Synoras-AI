// A check of the Markdown table repair (there is no frontend test setup in this project).
// Run from frontend/:  node --no-warnings scripts/check-markdown.mjs
//
// It draws the broken answer from a real chat with the same libraries as the app and looks at
// the resulting HTML.

import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import remarkCells from "../src/lib/remark-cells.ts";

export const BROKEN = `### Task 1 - Initialize repo and virtualenv

| Step | What to do | Command(s) |
|------|------------|------------|
| 1 | Create the project folder | \`\`\`bash<br>mkdir live-traffic-sniffer && cd live-traffic-sniffer<br>\`\`\` |
| 2 | Start Git | bash<br>git init<br>git add .<br> |
| 3 | Virtual environment | \`python -m venv .venv<br/>source .venv/bin/activate\` |
| 4 | Read the notes | Line one<br />Line two |

Outside a table: \`a<br>b\` and text<br>more text.

\`\`\`bash
echo "<br> stays inside a real code block"
\`\`\`

<script>alert(1)</script>
`;

function draw(text) {
  const code = ({ node, children }) => createElement("code", { "data-block": node?.properties?.dataBlock }, children);
  return renderToStaticMarkup(createElement(ReactMarkdown, { remarkPlugins: [remarkGfm, remarkCells], components: { code } }, text));
}

const html = draw(BROKEN);
const outsideFence = html.replace(/echo [^<]*&lt;br&gt;[^<]*/, "");
const checks = {
  "no literal <br> is left": !outsideFence.includes("&lt;br"),
  "a real code block keeps its text": html.includes("&lt;br&gt; stays inside a real code block"),
  "fenced cell becomes a bash block": html.includes('data-block="bash">mkdir live-traffic-sniffer &amp;&amp; cd live-traffic-sniffer</code>'),
  "plain 'bash<br>' cell becomes a bash block": html.includes('data-block="bash">git init\ngit add .</code>'),
  "each command keeps its own line": html.includes("python -m venv .venv\nsource .venv/bin/activate"),
  "no stray 'bash' text in a cell": !/>\s*bash\s*(<br\/>|<\/td>)/.test(html),
  "normal text gets a line break": /Line one<br\/>\s*Line two/.test(html),
  "raw HTML is shown as text, never run": !html.includes("<script>") && html.includes("&lt;script&gt;"),
};

let failed = 0;
for (const [name, ok] of Object.entries(checks)) {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}`);
  if (!ok) failed += 1;
}
assert.equal(failed, 0, `${failed} check(s) failed`);
console.log(`${Object.keys(checks).length} checks passed`);
