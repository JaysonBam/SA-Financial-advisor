#!/usr/bin/env node
import fs from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const dependencyRoot = process.env.CODEX_NODE_MODULES;
if (!dependencyRoot) throw new Error("Set CODEX_NODE_MODULES to the bundled node_modules directory");
const artifactEntry = require.resolve("@oai/artifact-tool", { paths: [dependencyRoot] });
const { FileBlob, SpreadsheetFile } = await import(pathToFileURL(artifactEntry).href);

const workbookPath = path.resolve(process.argv[2]);
const mode = process.argv[3] || "formula";
const outDir = path.dirname(workbookPath);
const workbook = await SpreadsheetFile.importXlsx(await FileBlob.load(workbookPath));

if (mode === "formula") {
  const result = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A", options: { useRegex: true, maxResults: 300 }, summary: "final formula error scan" });
  const target = path.join(outDir, "formula-scan.json");
  await fs.writeFile(target, JSON.stringify(result, null, 2));
  console.log(JSON.stringify({ mode, target }));
} else if (mode === "inspect") {
  const result = await workbook.inspect({ kind: "sheet", include: "id,name", range: "A1:N20" });
  const target = path.join(outDir, "workbook-inspect.json");
  await fs.writeFile(target, JSON.stringify(result, null, 2));
  console.log(JSON.stringify({ mode, target }));
} else {
  const qaDir = path.join(outDir, "qa-previews");
  await fs.mkdir(qaDir, { recursive: true });
  const preview = await workbook.render({ sheetName: mode, autoCrop: "all", scale: 0.7, format: "png" });
  const target = path.join(qaDir, `${mode}.png`);
  await fs.writeFile(target, new Uint8Array(await preview.arrayBuffer()));
  console.log(JSON.stringify({ mode: "render", sheet: mode, target }));
  // The bundled renderer can fault during native teardown on Windows after a
  // successful PNG write. Exit immediately after the awaited save.
  process.reallyExit(0);
}
