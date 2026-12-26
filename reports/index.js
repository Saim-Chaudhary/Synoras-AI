// Draws one report. The backend sends the content as JSON on stdin; the PDF comes out on stdout.
// This program reads no database and no files of the app: it only lays out what it is given.
//
// Input: { title, user, date, notes: [text], sections: [ { heading, paragraphs?: [text],
//          bullets?: [text], table?: { columns: [text], widths?: [number|"*"], rows: [[text]] } } ] }

import PDFDocument from "pdfkit";

const INK = "#1c2321";
const MUTED = "#5b6664";
const LINE = "#c9d2d0";
const HEAD_FILL = "#eef4f3";
const MARGIN = 50;

async function readInput() {
  const chunks = [];
  for await (const chunk of process.stdin) chunks.push(chunk);
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

function draw(report) {
  const doc = new PDFDocument({
    size: "A4",
    margin: MARGIN,
    bufferPages: true, // keeps the pages open so page numbers can be added at the end
    info: { Title: report.title, Creator: "Synoras AI" },
  });
  doc.pipe(process.stdout);
  const width = doc.page.width - 2 * MARGIN;
  const bottom = () => doc.page.height - MARGIN;

  const text = (value, options = {}, size = 10.5, color = INK, font = "Helvetica") => {
    doc.font(font).fontSize(size).fillColor(color).text(value, MARGIN, doc.y, { width, ...options });
  };

  text("Synoras AI report", {}, 10, MUTED);
  text(report.title, {}, 20, INK, "Helvetica-Bold");
  text(`${report.user}  |  ${report.date}`, {}, 10, MUTED);
  doc.moveTo(MARGIN, doc.y + 6).lineTo(MARGIN + width, doc.y + 6).strokeColor(LINE).lineWidth(1).stroke();
  doc.y += 14;

  for (const section of report.sections) {
    if (doc.y > bottom() - 90) doc.addPage(); // never leave a heading alone at the foot of a page
    doc.y += 8;
    text(section.heading, {}, 13, INK, "Helvetica-Bold");
    doc.y += 4;
    for (const paragraph of section.paragraphs ?? []) {
      text(paragraph, { lineGap: 2 });
      doc.y += 4;
    }
    if (section.bullets?.length) {
      for (const bullet of section.bullets) {
        text(`-  ${bullet}`, { lineGap: 1 });
        doc.y += 2;
      }
    }
    const table = section.table;
    if (table?.rows.length) {
      doc.font("Helvetica").fontSize(9).fillColor(INK);
      doc.x = MARGIN;
      doc.table({
        columnStyles: (table.widths ?? table.columns.map(() => "*")).map((w) => ({ width: w })),
        rowStyles: (row) =>
          row === 0 ? { backgroundColor: HEAD_FILL, font: { src: "Helvetica-Bold" } } : {},
        defaultStyle: { border: 0.5, borderColor: LINE, padding: 4 },
        data: [table.columns, ...table.rows],
      });
      doc.font("Helvetica");
      doc.y += 6;
    }
  }

  if (report.notes?.length) {
    doc.y += 12;
    for (const note of report.notes) text(note, {}, 8.5, MUTED);
  }

  const pages = doc.bufferedPageRange();
  for (let index = 0; index < pages.count; index++) {
    doc.switchToPage(pages.start + index);
    doc.page.margins.bottom = 0; // writing below the margin would otherwise start a new page
    doc.font("Helvetica").fontSize(8.5).fillColor(MUTED)
      .text(`Page ${index + 1} of ${pages.count}`, MARGIN, doc.page.height - 32, { width, align: "center" });
  }
  doc.end();
}

try {
  draw(await readInput());
} catch (error) {
  // Only the kind of problem: the message could quote the report's content.
  process.stderr.write(`report failed: ${error.name}\n`);
  process.exitCode = 1;
}
