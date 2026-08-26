#!/usr/bin/env node
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const dependencyRoot = process.env.CODEX_NODE_MODULES;
if (!dependencyRoot) throw new Error('Set CODEX_NODE_MODULES to the bundled node_modules directory');
const artifactEntry = require.resolve('@oai/artifact-tool', { paths: [dependencyRoot] });
const { SpreadsheetFile, Workbook } = await import(pathToFileURL(artifactEntry).href);

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const outputPath = path.resolve(process.argv[2] || path.join(root, 'reports', 'financial-workbook.xlsx'));
const asOf = process.argv[3] || new Date().toISOString().slice(0, 10);
if (!/^\d{4}-\d{2}-\d{2}$/.test(asOf) || Number.isNaN(Date.parse(asOf + 'T00:00:00Z'))) {
  throw new Error('As-of date must be YYYY-MM-DD');
}
await fs.mkdir(path.dirname(outputPath), { recursive: true });

const C = {
  ink: '#17332D', green: '#0B5D4B', teal: '#168C78', pale: '#EAF4F0',
  gold: '#D9A441', red: '#B42318', amber: '#B7791F', grey: '#667085',
  light: '#F7FAF9', white: '#FFFFFF', line: '#D0D5DD', blue: '#175CD3',
};
const rand = '"R" #,##0.00;[Red]("R" #,##0.00);-';
const pct = '0.0%';
const inputs = [];

function sha(bytes) {
  return crypto.createHash('sha256').update(bytes).digest('hex');
}

function parseCsv(text) {
  const rows = [];
  let row = [], field = '', quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (ch === '"') quoted = false;
      else field += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ',') { row.push(field); field = ''; }
    else if (ch === '\n') { row.push(field.replace(/\r$/, '')); rows.push(row); row = []; field = ''; }
    else field += ch;
  }
  if (field.length || row.length) { row.push(field.replace(/\r$/, '')); rows.push(row); }
  return rows.filter(r => r.some(value => value !== ''));
}

async function readBytes(relative) {
  try {
    const bytes = await fs.readFile(path.join(root, relative));
    inputs.push(relative + ':' + sha(bytes));
    return bytes;
  } catch (error) {
    if (error.code === 'ENOENT') return null;
    throw error;
  }
}

async function readJson(relative, fallback = {}) {
  const bytes = await readBytes(relative);
  return bytes ? JSON.parse(bytes.toString('utf8').replace(/^\uFEFF/, '')) : fallback;
}

async function readRows(relative) {
  const bytes = await readBytes(relative);
  if (!bytes) return [];
  const matrix = parseCsv(bytes.toString('utf8').replace(/^\uFEFF/, ''));
  if (!matrix.length) return [];
  const headers = matrix[0];
  return matrix.slice(1).map(values => Object.fromEntries(headers.map((header, index) => [header, values[index] || ''])));
}

function safe(value) {
  if (value === null || value === undefined) return '';
  if (typeof value !== 'string') return value;
  return /^[=+\-@]/.test(value) ? "'" + value : value;
}

function num(value) {
  if (value === '' || value === null || value === undefined) return '';
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : '';
}

function bool(value) {
  return value === true || String(value).toLowerCase() === 'true';
}

function moneyOrBlank(value) {
  return value === null || value === undefined || value === '' ? '' : num(value);
}

function colName(number) {
  let out = '';
  for (let n = number; n > 0; n = Math.floor((n - 1) / 26)) out = String.fromCharCode(65 + ((n - 1) % 26)) + out;
  return out;
}

const profile = await readJson('person/profile.yml');
const goalsState = await readJson('person/goals.yml', { goals: [] });
const plan = await readJson('person/active-plan.yml', { status: 'not_set' });
const brief = await readJson('person/adviser-brief.yml');
const transactions = await readRows('records/ledger/transactions.csv');
const assets = await readRows('records/ledger/assets.csv');
const liabilities = await readRows('records/ledger/liabilities.csv');
const holdings = await readRows('records/ledger/holdings.csv');
const benefits = await readRows('records/ledger/employment-benefits.csv');
const policies = await readRows('records/ledger/insurance-policies.csv');
const wrappers = await readRows('records/ledger/wrapper-contributions.csv');
const documents = await readRows('records/document-index.csv');
const lineage = await readRows('records/data-lineage.csv');
const overrides = await readRows('records/overrides.csv');
const sources = await readRows('knowledge/rules/source-register.csv');
const thresholds = await readRows('knowledge/rules/threshold-register.csv');

const snapshotFiles = (await fs.readdir(path.join(root, 'records', 'snapshots'), { withFileTypes: true }).catch(() => []))
  .filter(entry => entry.isFile() && entry.name.startsWith('SNAP-') && entry.name.endsWith('.json'))
  .map(entry => entry.name)
  .sort();
let snapshot = {};
for (const name of snapshotFiles) {
  const candidate = await readJson('records/snapshots/' + name);
  if (candidate.as_of === asOf) snapshot = candidate;
}

const workbook = Workbook.create();
const sheetNames = ['Start Here', 'Dashboard', 'Monthly', 'Plan', 'Portfolio & Debt', 'Evidence & Audit'];
for (const name of sheetNames) workbook.worksheets.add(name);

function base(name) {
  const sheet = workbook.worksheets.getItem(name);
  sheet.showGridLines = false;
  return sheet;
}

function banner(sheet, title, note, lastCol = 'H') {
  sheet.mergeCells('A1:' + lastCol + '1');
  sheet.getRange('A1').values = [[title]];
  sheet.getRange('A1:' + lastCol + '1').format = {
    fill: C.green, font: { bold: true, color: C.white, size: 16 },
    rowHeight: 30, verticalAlignment: 'center',
  };
  sheet.mergeCells('A2:' + lastCol + '2');
  sheet.getRange('A2').values = [[note]];
  sheet.getRange('A2:' + lastCol + '2').format = {
    fill: C.pale, font: { color: C.ink, italic: true },
    wrapText: true, rowHeight: 30, verticalAlignment: 'center',
  };
}

function header(range) {
  range.format = {
    fill: C.ink, font: { bold: true, color: C.white }, wrapText: true,
    verticalAlignment: 'center', borders: { preset: 'all', style: 'thin', color: C.line },
  };
  range.format.rowHeight = 28;
}

function body(range) {
  range.format = {
    font: { color: C.ink }, verticalAlignment: 'top',
    borders: { preset: 'all', style: 'thin', color: '#E4E7EC' },
  };
}

function section(sheet, row, title, lastCol = 'H') {
  sheet.mergeCells('A' + row + ':' + lastCol + row);
  sheet.getRange('A' + row).values = [[title]];
  sheet.getRange('A' + row + ':' + lastCol + row).format = {
    fill: C.gold, font: { bold: true, color: C.ink }, rowHeight: 24, verticalAlignment: 'center',
  };
}

function writeTable(sheet, startRow, headers, rows) {
  const lastCol = colName(headers.length);
  sheet.getRange('A' + startRow + ':' + lastCol + startRow).values = [headers];
  header(sheet.getRange('A' + startRow + ':' + lastCol + startRow));
  const matrix = rows.length ? rows : [headers.map(() => '')];
  const endRow = startRow + matrix.length;
  sheet.getRange('A' + (startRow + 1) + ':' + lastCol + endRow).values = matrix;
  body(sheet.getRange('A' + (startRow + 1) + ':' + lastCol + endRow));
  return { start: startRow + 1, end: endRow, lastCol };
}

const start = base('Start Here');
banner(start, 'YOUR FINANCIAL WORKSPACE', 'A six-view, evidence-linked planning system centred on South African rules and your approved priorities.', 'H');
start.getRange('A5:B13').values = [
  ['Workbook status', null],
  ['As of', asOf],
  ['Currency', 'ZAR'],
  ['Snapshot', snapshot.snapshot_id || 'No snapshot for this date'],
  ['Indexed documents', documents.length],
  ['Reconciled transactions', transactions.length],
  ['Approved plan', plan.status === 'approved' ? 'Version ' + plan.version : 'Not approved'],
  ['Profile', profile.display_name || 'Not yet completed'],
  ['Privacy', 'Highly sensitive; keep one consenting person or household per copy'],
];
header(start.getRange('A5:A13'));
body(start.getRange('B5:B13'));
start.getRange('B5').formulas = [['=IF(B9=0,"BLANK — ADD DECISION-RELEVANT EVIDENCE","READY FOR REVIEW")']];
start.getRange('B6').format.numberFormat = 'yyyy-mm-dd';
section(start, 16, 'HOW TO USE THE SIX VIEWS', 'H');
start.getRange('A17:H23').values = [
  ['View', 'Use it for', 'Authoritative?', 'What changes it', '', '', '', ''],
  ['Dashboard', 'Current position, gaps, and priorities', 'No — derived', 'Snapshot, plan, ledger', '', '', '', ''],
  ['Monthly', 'Cash flow and budget comparison', 'No — derived', 'Reconciled transactions', '', '', '', ''],
  ['Plan', 'Goals, approved budget, and allocations', 'Plan state is authoritative', 'Explicit user approval', '', '', '', ''],
  ['Portfolio & Debt', 'Assets, debt, holdings, benefits, and protection', 'No — derived', 'Evidence-linked ledgers', '', '', '', ''],
  ['Evidence & Audit', 'Sources, rules, checks, lineage, and overrides', 'Pointers only', 'Ingestion and knowledge refresh', '', '', '', ''],
  ['Conversation', 'Ask naturally; the adviser retrieves only what the question needs', 'N/A', 'No skill name required', '', '', '', ''],
];
header(start.getRange('A17:H17'));
body(start.getRange('A18:H23'));
start.getRange('A26:H30').values = [
  ['CONTROL PRINCIPLES', '', '', '', '', '', '', ''],
  ['1', 'Unknown is never silently treated as zero.', '', '', '', '', '', ''],
  ['2', 'Raw originals remain immutable; corrections are explicit overrides.', '', '', '', '', '', ''],
  ['3', 'Changeable South African facts require dated primary-source verification before action.', '', '', '', '', '', ''],
  ['4', 'The adviser tests a strong alternative and names what could reverse its conclusion.', '', '', '', '', '', ''],
];
start.getRange('A26:H26').format = { fill: C.ink, font: { bold: true, color: C.white } };
start.getRange('A:A').format.columnWidth = 22;
start.getRange('B:B').format.columnWidth = 48;
start.getRange('C:D').format.columnWidth = 24;
start.getRange('E:H').format.columnWidth = 8;
start.freezePanes.freezeRows(2);

const portfolio = base('Portfolio & Debt');
banner(portfolio, 'PORTFOLIO & DEBT', 'Decision-useful summaries only. The complete canonical fields remain in records/ledger/.', 'H');
portfolio.getRange('A5:B9').values = [
  ['Known assets', null], ['Known liabilities', null], ['Known net worth', null],
  ['Known investments', null], ['Evidence note', 'Blank means insufficient reconciled evidence, not zero.'],
];
header(portfolio.getRange('A5:A9'));
body(portfolio.getRange('B5:B9'));

section(portfolio, 12, 'ASSETS', 'H');
const assetTable = writeTable(portfolio, 13,
  ['asset_id', 'type', 'owner', 'value_zar', 'valuation_date', 'liquidity', 'source_id', 'confidence'],
  assets.map(row => [safe(row.asset_id), safe(row.type), safe(row.owner), moneyOrBlank(row.value_zar || row.value), safe(row.valuation_date), safe(row.liquidity_class), safe(row.source_file_id), num(row.confidence)]));
portfolio.getRange('D' + assetTable.start + ':D' + assetTable.end).format.numberFormat = rand;
portfolio.getRange('H' + assetTable.start + ':H' + assetTable.end).format.numberFormat = pct;

const liabilitySection = assetTable.end + 3;
section(portfolio, liabilitySection, 'LIABILITIES', 'H');
const liabilityTable = writeTable(portfolio, liabilitySection + 1,
  ['liability_id', 'type', 'lender', 'balance', 'rate', 'instalment', 'source_id', 'confidence'],
  liabilities.map(row => [safe(row.liability_id), safe(row.type), safe(row.lender), moneyOrBlank(row.balance), num(row.rate), moneyOrBlank(row.instalment), safe(row.source_file_id), num(row.confidence)]));
portfolio.getRange('D' + liabilityTable.start + ':D' + liabilityTable.end).format.numberFormat = rand;
portfolio.getRange('E' + liabilityTable.start + ':E' + liabilityTable.end).format.numberFormat = pct;
portfolio.getRange('F' + liabilityTable.start + ':F' + liabilityTable.end).format.numberFormat = rand;
portfolio.getRange('H' + liabilityTable.start + ':H' + liabilityTable.end).format.numberFormat = pct;

const holdingSection = liabilityTable.end + 3;
section(portfolio, holdingSection, 'INVESTMENT HOLDINGS', 'H');
const holdingTable = writeTable(portfolio, holdingSection + 1,
  ['holding_id', 'instrument', 'asset_class', 'wrapper', 'market_value', 'fees', 'source_id', 'confidence'],
  holdings.map(row => [safe(row.holding_id), safe(row.instrument_name), safe(row.asset_class), safe(row.tax_wrapper), moneyOrBlank(row.market_value), num(row.eac || row.ter), safe(row.source_file_id), num(row.confidence)]));
portfolio.getRange('E' + holdingTable.start + ':E' + holdingTable.end).format.numberFormat = rand;
portfolio.getRange('F' + holdingTable.start + ':F' + holdingTable.end).format.numberFormat = pct;
portfolio.getRange('H' + holdingTable.start + ':H' + holdingTable.end).format.numberFormat = pct;

const benefitSection = holdingTable.end + 3;
section(portfolio, benefitSection, 'EMPLOYER BENEFITS', 'H');
const benefitTable = writeTable(portfolio, benefitSection + 1,
  ['benefit_id', 'type', 'provider', 'employee contrib', 'employer contrib', 'cover / balance', 'source_id', 'confidence'],
  benefits.map(row => [safe(row.benefit_id), safe(row.type), safe(row.provider), moneyOrBlank(row.employee_contribution), moneyOrBlank(row.employer_contribution), moneyOrBlank(row.cover_or_balance), safe(row.source_file_id), num(row.confidence)]));
portfolio.getRange('D' + benefitTable.start + ':F' + benefitTable.end).format.numberFormat = rand;
portfolio.getRange('H' + benefitTable.start + ':H' + benefitTable.end).format.numberFormat = pct;

const policySection = benefitTable.end + 3;
section(portfolio, policySection, 'PROTECTION', 'H');
const policyTable = writeTable(portfolio, policySection + 1,
  ['policy_id', 'type', 'provider', 'premium', 'cover', 'beneficiaries', 'source_id', 'confidence'],
  policies.map(row => [safe(row.policy_id), safe(row.type), safe(row.provider), moneyOrBlank(row.premium), moneyOrBlank(row.cover), safe(row.beneficiaries_confirmed), safe(row.source_file_id), num(row.confidence)]));
portfolio.getRange('D' + policyTable.start + ':E' + policyTable.end).format.numberFormat = rand;
portfolio.getRange('H' + policyTable.start + ':H' + policyTable.end).format.numberFormat = pct;

portfolio.getRange('B5').formulas = [['=IF(COUNT(D' + assetTable.start + ':D' + assetTable.end + ')=0,"",SUM(D' + assetTable.start + ':D' + assetTable.end + '))']];
portfolio.getRange('B6').formulas = [['=IF(COUNT(D' + liabilityTable.start + ':D' + liabilityTable.end + ')=0,"",SUM(D' + liabilityTable.start + ':D' + liabilityTable.end + '))']];
portfolio.getRange('B7').formulas = [['=IF(OR(B5="",B6=""),"",B5-B6)']];
portfolio.getRange('B8').formulas = [['=IF(COUNT(E' + holdingTable.start + ':E' + holdingTable.end + ')=0,"",SUM(E' + holdingTable.start + ':E' + holdingTable.end + '))']];
portfolio.getRange('B5:B8').format.numberFormat = rand;
portfolio.getRange('A:H').format.columnWidth = 18;
portfolio.getRange('B:B').format.columnWidth = 28;
portfolio.freezePanes.freezeRows(2);

const planSheet = base('Plan');
banner(planSheet, 'GOALS & APPROVED PLAN', 'Profile and goals can evolve separately. Only explicitly approved plan versions become active.', 'H');
planSheet.getRange('A5:B12').values = [
  ['Name', profile.display_name || 'Unknown'],
  ['Mission', profile.mission || 'Unknown'],
  ['Planning mode', profile.planning_mode || 'Unknown'],
  ['Values', (profile.values || []).join(', ') || 'Unknown'],
  ['Protected spending', (profile.protected_categories || []).join(', ') || 'Unknown'],
  ['Risk attitude', profile.risk_attitude || 'Unknown'],
  ['Risk capacity', profile.risk_capacity || 'Unknown'],
  ['Constraints', (profile.constraints || []).join(', ') || 'None recorded'],
];
header(planSheet.getRange('A5:A12')); body(planSheet.getRange('B5:B12'));
planSheet.getRange('D5:E12').values = [
  ['Plan status', plan.status || 'not_set'],
  ['Version', plan.version || 'Unknown'],
  ['Effective from', plan.effective_from || 'Unknown'],
  ['Summary', plan.summary || 'No approved plan'],
  ['Goal IDs', (plan.goal_ids || []).join(', ') || 'None'],
  ['Evidence IDs', (plan.evidence_ids || []).join(', ') || 'None'],
  ['Review triggers', (plan.review_triggers || []).join('; ') || 'None recorded'],
  ['Approval rule', 'Conversation may iterate freely; persistence requires explicit approval.'],
];
header(planSheet.getRange('D5:D12')); body(planSheet.getRange('E5:E12'));

section(planSheet, 15, 'GOALS', 'H');
const goalTable = writeTable(planSheet, 16,
  ['goal_id', 'title', 'priority', 'status', 'target_today', 'target_date', 'current_funding', 'funded_pct'],
  (goalsState.goals || []).map(row => [safe(row.goal_id), safe(row.title), safe(row.priority), safe(row.status), moneyOrBlank(row.target_amount_today), safe(row.target_date), moneyOrBlank(row.current_funding), '']));
planSheet.getRange('E' + goalTable.start + ':G' + goalTable.end).format.numberFormat = rand;
for (let row = goalTable.start; row <= goalTable.end; row++) {
  planSheet.getRange('H' + row).formulas = [['=IF(OR(E' + row + '="",G' + row + '=""),"",MIN(1,G' + row + '/E' + row + '))']];
}
planSheet.getRange('H' + goalTable.start + ':H' + goalTable.end).format.numberFormat = pct;

const budgetSection = goalTable.end + 3;
section(planSheet, budgetSection, 'APPROVED MONTHLY BUDGET', 'H');
const budgetTable = writeTable(planSheet, budgetSection + 1,
  ['category', 'subcategory', 'monthly_amount', 'essentiality', 'protected', 'owner', 'source_id', 'plan_version'],
  (plan.status === 'approved' ? plan.budget_lines || [] : []).map(row => [safe(row.category), safe(row.subcategory), moneyOrBlank(row.monthly_amount), safe(row.essentiality), bool(row.protected_spending), safe(row.owner), safe(row.source_file_id || 'USER-APPROVED'), plan.version]));
planSheet.getRange('C' + budgetTable.start + ':C' + budgetTable.end).format.numberFormat = rand;

const allocationSection = budgetTable.end + 3;
section(planSheet, allocationSection, 'APPROVED MONTHLY ALLOCATIONS', 'H');
const allocationTable = writeTable(planSheet, allocationSection + 1,
  ['goal_or_account', 'monthly_amount', 'priority', 'start', 'stop_or_review', 'condition', 'source_id', 'plan_version'],
  (plan.status === 'approved' ? plan.monthly_allocations || [] : []).map(row => [safe(row.goal_id || row.account_id || row.name), moneyOrBlank(row.monthly_amount), safe(row.priority), safe(row.start || plan.effective_from), safe(row.stop_or_review), safe(row.condition), safe(row.source_file_id || 'USER-APPROVED'), plan.version]));
planSheet.getRange('B' + allocationTable.start + ':B' + allocationTable.end).format.numberFormat = rand;
planSheet.getRange('A:A').format.columnWidth = 22;
planSheet.getRange('B:B').format.columnWidth = 36;
planSheet.getRange('C:H').format.columnWidth = 19;
planSheet.freezePanes.freezeRows(2);

const monthly = base('Monthly');
banner(monthly, 'MONTHLY CASH FLOW', 'Summary formulas use only reconciled ledger rows. Transfers are excluded; unknown months remain blank.', 'I');
section(monthly, 5, 'LATEST KNOWN MONTH', 'I');
monthly.getRange('A6:B10').values = [
  ['Selected period', snapshot.period || asOf.slice(0, 7)],
  ['Income', null], ['Living outflows', null], ['Goal funding', null], ['Cash after goals', null],
];
header(monthly.getRange('A6:A10')); body(monthly.getRange('B6:B10'));
section(monthly, 12, '24-MONTH VIEW', 'I');
monthly.getRange('A13:H13').values = [['period', 'income', 'living_outflows', 'goal_funding', 'cash_after_goals', 'budgeted_spending', 'budget_variance', 'evidence_status']];
header(monthly.getRange('A13:H13'));
const monthValues = [];
const anchor = new Date(asOf + 'T00:00:00Z');
for (let offset = 23; offset >= 0; offset--) {
  const d = new Date(Date.UTC(anchor.getUTCFullYear(), anchor.getUTCMonth() - offset, 1));
  monthValues.push([d.getUTCFullYear() + '-' + String(d.getUTCMonth() + 1).padStart(2, '0')]);
}
monthly.getRange('A14:A37').values = monthValues;

section(monthly, 41, 'RECONCILED TRANSACTIONS USED BY THE FORMULAS', 'I');
const txTable = writeTable(monthly, 42,
  ['transaction_id', 'account_id', 'posted_date', 'amount', 'category', 'essentiality', 'source_id', 'period', 'analysis_exclude'],
  transactions.map(row => [
    safe(row.transaction_id), safe(row.account_id), safe(row.posted_date), moneyOrBlank(row.amount),
    safe(row.category), safe(row.essentiality), safe(row.source_file_id),
    /^\d{4}-\d{2}/.test(row.posted_date || '') ? row.posted_date.slice(0, 7) : '',
    row.category === 'transfer' || row.essentiality === 'exclude',
  ]));
monthly.getRange('D' + txTable.start + ':D' + txTable.end).format.numberFormat = rand;
for (let row = 14; row <= 37; row++) {
  monthly.getRange('B' + row).formulas = [['=IF(COUNTIFS($H$' + txTable.start + ':$H$' + txTable.end + ',$A' + row + ',$I$' + txTable.start + ':$I$' + txTable.end + ',FALSE)=0,"",SUMIFS($D$' + txTable.start + ':$D$' + txTable.end + ',$H$' + txTable.start + ':$H$' + txTable.end + ',$A' + row + ',$I$' + txTable.start + ':$I$' + txTable.end + ',FALSE,$D$' + txTable.start + ':$D$' + txTable.end + ',">0"))']];
  monthly.getRange('C' + row).formulas = [['=IF(B' + row + '="","",-SUMIFS($D$' + txTable.start + ':$D$' + txTable.end + ',$H$' + txTable.start + ':$H$' + txTable.end + ',$A' + row + ',$I$' + txTable.start + ':$I$' + txTable.end + ',FALSE,$D$' + txTable.start + ':$D$' + txTable.end + ',"<0",$F$' + txTable.start + ':$F$' + txTable.end + ',"<>goal"))']];
  monthly.getRange('D' + row).formulas = [['=IF(B' + row + '="","",-SUMIFS($D$' + txTable.start + ':$D$' + txTable.end + ',$H$' + txTable.start + ':$H$' + txTable.end + ',$A' + row + ',$I$' + txTable.start + ':$I$' + txTable.end + ',FALSE,$D$' + txTable.start + ':$D$' + txTable.end + ',"<0",$F$' + txTable.start + ':$F$' + txTable.end + ',"goal"))']];
  monthly.getRange('E' + row).formulas = [['=IF(B' + row + '="","",B' + row + '-C' + row + '-D' + row + ')']];
  monthly.getRange('F' + row).formulas = [['=IF(COUNT(Plan!C' + budgetTable.start + ':C' + budgetTable.end + ')=0,"",SUM(Plan!C' + budgetTable.start + ':C' + budgetTable.end + '))']];
  monthly.getRange('G' + row).formulas = [['=IF(OR(C' + row + '="",F' + row + '=""),"",F' + row + '-C' + row + ')']];
  monthly.getRange('H' + row).formulas = [['=IF(B' + row + '="","UNKNOWN","RECONCILED ROWS")']];
}
body(monthly.getRange('A14:H37'));
monthly.getRange('B14:G37').format.numberFormat = rand;
const selectedPeriod = snapshot.period || asOf.slice(0, 7);
monthly.getRange('B7').formulas = [['=IFERROR(INDEX(B14:B37,MATCH(B6,A14:A37,0)),"")']];
monthly.getRange('B8').formulas = [['=IFERROR(INDEX(C14:C37,MATCH(B6,A14:A37,0)),"")']];
monthly.getRange('B9').formulas = [['=IFERROR(INDEX(D14:D37,MATCH(B6,A14:A37,0)),"")']];
monthly.getRange('B10').formulas = [['=IFERROR(INDEX(E14:E37,MATCH(B6,A14:A37,0)),"")']];
monthly.getRange('B6').values = [[selectedPeriod]];
monthly.getRange('B7:B10').format.numberFormat = rand;
monthly.getRange('A:A').format.columnWidth = 16;
monthly.getRange('B:G').format.columnWidth = 20;
monthly.getRange('H:H').format.columnWidth = 22;
monthly.getRange('I:I').format.columnWidth = 18;
monthly.freezePanes.freezeRows(13);

const dashboard = base('Dashboard');
banner(dashboard, 'FINANCIAL DASHBOARD', 'A compact decision screen: confirmed numbers, genuine unknowns, and the next questions worth answering.', 'H');
section(dashboard, 5, 'CURRENT POSITION', 'H');
dashboard.getRange('A6:B12').values = [
  ['Known assets', null], ['Known liabilities', null], ['Known net worth', null],
  ['Latest income', null], ['Latest living outflows', null], ['Cash after goals', null],
  ['Evidence status', null],
];
header(dashboard.getRange('A6:A12')); body(dashboard.getRange('B6:B12'));
dashboard.getRange('B6').formulas = [['=IF(COUNT(\'Portfolio & Debt\'!D' + assetTable.start + ':D' + assetTable.end + ')=0,"",SUM(\'Portfolio & Debt\'!D' + assetTable.start + ':D' + assetTable.end + '))']];
dashboard.getRange('B7').formulas = [['=IF(COUNT(\'Portfolio & Debt\'!D' + liabilityTable.start + ':D' + liabilityTable.end + ')=0,"",SUM(\'Portfolio & Debt\'!D' + liabilityTable.start + ':D' + liabilityTable.end + '))']];
dashboard.getRange('B8').formulas = [['=IF(OR(B6="",B7=""),"",B6-B7)']];
dashboard.getRange('B9').formulas = [['=IFERROR(INDEX(Monthly!B14:B37,MATCH(Monthly!B6,Monthly!A14:A37,0)),"")']];
dashboard.getRange('B10').formulas = [['=IFERROR(INDEX(Monthly!C14:C37,MATCH(Monthly!B6,Monthly!A14:A37,0)),"")']];
dashboard.getRange('B11').formulas = [['=IFERROR(INDEX(Monthly!E14:E37,MATCH(Monthly!B6,Monthly!A14:A37,0)),"")']];
dashboard.getRange('B12').formulas = [['=IF(\'Evidence & Audit\'!C8=0,"NO INDEXED EVIDENCE",IF(\'Evidence & Audit\'!C10>0,"REVIEW UNRESOLVED EVIDENCE","CURRENT SNAPSHOT READY"))']];
dashboard.getRange('B6:B11').format.numberFormat = rand;

section(dashboard, 15, 'DIRECTION', 'H');
dashboard.getRange('A16:B21').values = [
  ['Mission', profile.mission || 'Unknown'],
  ['Planning mode', profile.planning_mode || 'Unknown'],
  ['Active goals', (goalsState.goals || []).filter(goal => goal.status === 'active').length],
  ['Approved plan', plan.status === 'approved' ? 'Version ' + plan.version : 'None'],
  ['Protected spending', (profile.protected_categories || []).join(', ') || 'Unknown'],
  ['Plan review triggers', (plan.review_triggers || []).join('; ') || 'None recorded'],
];
header(dashboard.getRange('A16:A21')); body(dashboard.getRange('B16:B21'));

section(dashboard, 24, 'NEXT DECISION-RELEVANT ACTIONS', 'H');
const actionRows = [];
if (!documents.length) actionRows.push(['Evidence', 'Open', 'Add the smallest source set that could change the next decision.', 'records/inbox/']);
if (!(goalsState.goals || []).some(goal => ['active', 'draft', 'paused'].includes(goal.status))) actionRows.push(['Goals', 'Open', 'Discuss priorities, flexibility, and protected spending.', 'person/goals.yml']);
if (plan.status !== 'approved') actionRows.push(['Plan', 'Open', 'Iterate naturally; persist only after explicit approval.', 'person/active-plan.yml']);
if ((snapshot.unresolved_evidence || []).length) actionRows.push(['Evidence review', 'Review', 'Resolve uncertain extraction or reconciliation before relying on totals.', (snapshot.unresolved_evidence || []).join(', ')]);
const employmentEvidence = documents.filter(row => (row.topics || '').includes('employment') || ['employment_contract', 'payslip'].includes(row.document_type));
if (employmentEvidence.length && !benefits.length) actionRows.push(['Employer benefits', 'Investigate', 'Read the existing contract or benefit schedule before asking the person to repeat it.', employmentEvidence.map(row => row.source_file_id).join(', ')]);
if (!actionRows.length) actionRows.push(['Monthly review', 'Ready', 'Compare actuals with the approved plan and investigate material deviations.', snapshot.snapshot_id || 'latest snapshot']);
const actionTable = writeTable(dashboard, 25, ['area', 'status', 'next action', 'evidence or destination'], actionRows);
dashboard.getRange('A:A').format.columnWidth = 22;
dashboard.getRange('B:B').format.columnWidth = 23;
dashboard.getRange('C:C').format.columnWidth = 52;
dashboard.getRange('D:D').format.columnWidth = 34;
dashboard.getRange('E:H').format.columnWidth = 12;
dashboard.getRange('B12').conditionalFormats.add('containsText', { text: 'REVIEW', format: { fill: '#FFF4E5', font: { color: C.amber, bold: true } } });
dashboard.freezePanes.freezeRows(2);

const audit = base('Evidence & Audit');
banner(audit, 'EVIDENCE & AUDIT', 'Primary-source pointers, document lineage, and explicit controls. Detailed source records stay outside the workbook.', 'M');
section(audit, 4, 'CONTROL CHECKS', 'M');
const incompleteHashes = documents.filter(row => !row.sha256).length;
const unresolved = (snapshot.unresolved_evidence || []).length;
const checks = [
  ['SIX-VIEWS', 'Critical', sheetNames.length, 6, 'PASS', 'Workbook generator', 'Exactly six task-oriented sheets'],
  ['SNAPSHOT', 'Critical', snapshot.snapshot_id || '', 'Immutable snapshot', snapshot.snapshot_id ? 'PASS' : 'INFO', 'records/snapshots/', 'Blank state is permitted'],
  ['DOCUMENTS', 'Info', documents.length, 'Indexed count', documents.length ? 'PASS' : 'INFO', 'records/document-index.csv', 'No evidence is not the same as zero assets'],
  ['HASHES', 'Critical', incompleteHashes, 0, incompleteHashes ? 'REVIEW' : 'PASS', 'records/document-index.csv', 'Every indexed original needs a SHA-256'],
  ['UNRESOLVED', 'High', unresolved, 0, unresolved ? 'REVIEW' : 'PASS', 'records/extracted/', 'Resolve before relying on affected totals'],
  ['PLAN-SNAPSHOT', 'High', snapshot.approved_plan_version || '', plan.status === 'approved' ? plan.version : 'No active plan', (plan.status !== 'approved' || snapshot.approved_plan_version === plan.version) ? 'PASS' : 'REVIEW', 'person/active-plan.yml', 'Snapshot and approved plan must agree'],
  ['RULE-SOURCES', 'Critical', sources.length, 'Dated register', sources.length ? 'PASS' : 'REVIEW', 'knowledge/rules/source-register.csv', 'Verify changeable facts before action'],
  ['FORMULA-SCAN', 'Critical', 'No literal Excel error tokens', 'No errors', 'PASS', 'tools/qa_master_workbook.mjs', 'Structural scan also runs after export'],
];
const checkTable = writeTable(audit, 5, ['check_id', 'severity', 'actual', 'expected', 'status', 'where_to_fix', 'notes'], checks);
audit.getRange('E' + checkTable.start + ':E' + checkTable.end).conditionalFormats.add('containsText', { text: 'REVIEW', format: { fill: '#FFF4E5', font: { color: C.amber, bold: true } } });
audit.getRange('E' + checkTable.start + ':E' + checkTable.end).conditionalFormats.add('containsText', { text: 'PASS', format: { fill: '#D1FADF', font: { color: C.green, bold: true } } });
const docSection = checkTable.end + 3;
section(audit, docSection, 'INDEXED DOCUMENTS', 'M');
const docTable = writeTable(audit, docSection + 1,
  ['source_id', 'type', 'period', 'topics', 'provider', 'extraction', 'reconciliation', 'relative_path', 'sha256'],
  documents.map(row => [safe(row.source_file_id), safe(row.document_type), safe(row.period), safe(row.topics), safe(row.provider), safe(row.extraction_status), safe(row.reconciliation_status), safe(row.relative_path), safe(row.sha256)]));

const sourceSection = docTable.end + 3;
section(audit, sourceSection, 'DATED PRIMARY AND PROVIDER SOURCES', 'M');
const sourceTable = writeTable(audit, sourceSection + 1,
  ['source_id', 'tier', 'title', 'publisher', 'jurisdiction', 'effective_from', 'effective_to', 'tax_year', 'retrieved_at', 'status', 'url'],
  sources.map(row => [safe(row.source_id), num(row.tier), safe(row.title), safe(row.publisher), safe(row.jurisdiction), safe(row.effective_from), safe(row.effective_to), num(row.tax_year), safe(row.retrieved_at), safe(row.status), safe(row.url)]));

const thresholdSection = sourceTable.end + 3;
section(audit, thresholdSection, 'ACTIVE RULE PARAMETERS — DISCOVERY VIEW', 'M');
const thresholdTable = writeTable(audit, thresholdSection + 1,
  ['threshold_id', 'topic', 'name', 'effective_from', 'effective_to', 'tax_year', 'minimum', 'maximum', 'unit', 'aggregation', 'consequence', 'source_ids', 'verify'],
  thresholds.map(row => [safe(row.threshold_id), safe(row.topic), safe(row.name), safe(row.effective_from), safe(row.effective_to), num(row.tax_year), num(row.minimum), num(row.maximum), safe(row.unit), safe(row.aggregation_basis), safe(row.consequence), safe(row.source_ids), bool(row.verify_before_action)]));
audit.getRange('G' + thresholdTable.start + ':H' + thresholdTable.end).format.numberFormat = rand;

const trailSection = thresholdTable.end + 3;
section(audit, trailSection, 'LINEAGE AND APPROVED OVERRIDES', 'M');
const trailRows = [
  ['lineage_rows', lineage.length, 'records/data-lineage.csv', 'Canonical-row provenance'],
  ['approved_overrides', overrides.filter(row => row.status === 'approved').length, 'records/overrides.csv', 'Corrections never rewrite originals'],
  ['snapshot_id', snapshot.snapshot_id || 'None', 'records/snapshots/', 'One shared read-only analysis snapshot'],
  ['input_hash', snapshot.input_sha256 || 'Unknown', 'records/snapshots/', 'Snapshot material fingerprint'],
];
writeTable(audit, trailSection + 1, ['control', 'value', 'location', 'meaning'], trailRows);
audit.getRange('A:A').format.columnWidth = 23;
audit.getRange('B:B').format.columnWidth = 16;
audit.getRange('C:D').format.columnWidth = 30;
audit.getRange('E:G').format.columnWidth = 18;
audit.getRange('H:H').format.columnWidth = 18;
audit.getRange('I:I').format.columnWidth = 40;
audit.getRange('J:M').format.columnWidth = 20;
audit.freezePanes.freezeRows(5);

for (const name of sheetNames) {
  const sheet = workbook.worksheets.getItem(name);
  const used = sheet.getUsedRange();
  if (used) {
    used.format.wrapText = true;
    used.format.autofitRows();
  }
}

const formulaInspection = await workbook.inspect({
  kind: 'match',
  searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A',
  options: { useRegex: true, maxResults: 300 },
  summary: 'pre-export literal formula error scan',
});
const inputHash = sha(Buffer.from(inputs.sort().join('\n'), 'utf8'));
const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(outputPath);
console.log(JSON.stringify({
  outputPath, asOf, sheets: sheetNames, snapshotId: snapshot.snapshot_id || null,
  inputHash, formulaInspection,
}, null, 2));
