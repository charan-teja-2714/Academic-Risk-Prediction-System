/**
 * Zero-dependency browser OOXML (.xlsx) structural inspector & Task 8 client-side validator.
 *
 * Uses native Web APIs: DataView, TextDecoder, DecompressionStream("deflate-raw"), DOMParser.
 * Reads ZIP Central Directory, checks unsafe OOXML parts (vbaProject/externalLinks/embeddings),
 * enforces 15 MB size limit + 100x client-side expansion guard, detects formulas, validates
 * exact v0.3.1 sheet & header contracts, and runs core row-level checks.
 *
 * IMPORTANT: Client-side validation is for preview feedback only and does NOT replace
 * backend security scanning, tenant authorization, regulation checksum verification, or DB FK checks.
 */

import {
  ALLOWED_ENUMS,
  FORBIDDEN_PII_HEADER_PATTERN,
  MAX_PREVIEW_ROWS_PER_SHEET,
  MAX_REPORTED_ISSUES,
  MAX_UPLOAD_BYTES,
  MAX_ZIP_EXPANSION_RATIO,
  SEMESTER_LEVEL_TEMPLATE_CONTRACT,
  SUBJECT_LEVEL_TEMPLATE_CONTRACT,
  type ParsedSheetSummary,
  type SheetContract,
  type TemplateContract,
  type TemplateScope,
  type ValidationIssue,
  type WorkbookValidationReport,
} from "./engineeringTemplateContracts";
import { isValidIsoDate } from "./demoCalculations";

type CellValue = string | number | boolean | null;

interface ZipEntry {
  name: string;
  method: number;
  compressedSize: number;
  uncompressedSize: number;
  localHeaderOffset: number;
}

interface ParsedWorksheet {
  rows: Array<{ excelRow: number; cells: Map<number, CellValue> }>;
  formulaCells: Array<{ excelRow: number; colIndex: number }>;
}

const SUBJECT_SIGNATURE_SHEETS = [
  "Subjects_Offerings",
  "Assessment_Components",
  "Student_Enrollments",
  "Attendance_Snapshots",
  "Assessment_Marks",
];
const SEMESTER_SIGNATURE_SHEETS = ["Semester_Snapshot_Inputs", "Final_Semester_Outcomes"];

function colLettersToIndex(ref: string): number {
  const letters = ref.replace(/\d+/g, "").toUpperCase();
  let idx = 0;
  for (let i = 0; i < letters.length; i += 1) {
    idx = idx * 26 + (letters.charCodeAt(i) - 64);
  }
  return idx - 1;
}

function excelSerialToIsoDate(serial: number): string | null {
  if (!Number.isFinite(serial) || serial < 1 || serial > 100000) return null;
  // Excel 1900 epoch with Lotus 1-2-3 leap-year offset (25569 days between 1899-12-30 and 1970-01-01)
  const utcMs = Math.round((serial - 25569) * 86400 * 1000);
  const dt = new Date(utcMs);
  if (Number.isNaN(dt.getTime())) return null;
  const y = dt.getUTCFullYear();
  const m = String(dt.getUTCMonth() + 1).padStart(2, "0");
  const d = String(dt.getUTCDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function readZipCentralDirectory(bytes: Uint8Array): ZipEntry[] {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  // Locate End of Central Directory signature 0x06054b50 from end (max comment = 65535)
  const minOffset = Math.max(0, bytes.length - 65557);
  let eocd = -1;
  for (let i = bytes.length - 22; i >= minOffset; i -= 1) {
    if (view.getUint32(i, true) === 0x06054b50) {
      eocd = i;
      break;
    }
  }
  if (eocd < 0) {
    throw new Error("File is not a valid ZIP / OOXML (.xlsx) archive.");
  }

  const totalEntries = view.getUint16(eocd + 10, true);
  const cdOffset = view.getUint32(eocd + 16, true);
  if (cdOffset >= bytes.length) {
    throw new Error("Corrupted ZIP central directory offset.");
  }

  const decoder = new TextDecoder("utf-8");
  const entries: ZipEntry[] = [];
  let ptr = cdOffset;

  for (let i = 0; i < totalEntries; i += 1) {
    if (ptr + 46 > bytes.length || view.getUint32(ptr, true) !== 0x02014b50) {
      throw new Error("Corrupted ZIP central directory header.");
    }
    const method = view.getUint16(ptr + 10, true);
    const compressedSize = view.getUint32(ptr + 20, true);
    const uncompressedSize = view.getUint32(ptr + 24, true);
    const nameLen = view.getUint16(ptr + 28, true);
    const extraLen = view.getUint16(ptr + 30, true);
    const commentLen = view.getUint16(ptr + 32, true);
    const localHeaderOffset = view.getUint32(ptr + 42, true);

    const nameBytes = bytes.subarray(ptr + 46, ptr + 46 + nameLen);
    const name = decoder.decode(nameBytes).replace(/\\/g, "/");
    entries.push({ name, method, compressedSize, uncompressedSize, localHeaderOffset });
    ptr += 46 + nameLen + extraLen + commentLen;
  }

  return entries;
}

async function extractZipEntryBytes(bytes: Uint8Array, entry: ZipEntry): Promise<Uint8Array> {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const lfh = entry.localHeaderOffset;
  if (lfh + 30 > bytes.length || view.getUint32(lfh, true) !== 0x04034b50) {
    throw new Error(`Invalid local file header for '${entry.name}'.`);
  }
  const nameLen = view.getUint16(lfh + 26, true);
  const extraLen = view.getUint16(lfh + 28, true);
  const dataStart = lfh + 30 + nameLen + extraLen;
  const compressed = bytes.subarray(dataStart, dataStart + entry.compressedSize);

  if (entry.method === 0) {
    return compressed;
  }
  if (entry.method !== 8) {
    throw new Error(`Unsupported ZIP compression method (${entry.method}) for '${entry.name}'.`);
  }
  if (typeof DecompressionStream === "undefined") {
    throw new Error("This browser does not support native deflate decompression required for .xlsx preview.");
  }

  const ds = new DecompressionStream("deflate-raw");
  const writer = ds.writable.getWriter();
  const ab = new ArrayBuffer(compressed.byteLength);
  new Uint8Array(ab).set(compressed);
  // Start reading concurrently before writing so large entries never deadlock on stream backpressure.
  const bufPromise = new Response(ds.readable).arrayBuffer();
  const writePromise = writer.write(new Uint8Array(ab)).then(() => writer.close());
  const [, buf] = await Promise.all([writePromise, bufPromise]);
  return new Uint8Array(buf);
}

function parseXmlDoc(xml: string, customParser?: (s: string) => Document): Document {
  if (customParser) return customParser(xml);
  const doc = new DOMParser().parseFromString(xml, "application/xml");
  const parseErr = doc.getElementsByTagName("parsererror");
  if (parseErr.length > 0) {
    throw new Error("Malformed XML inside workbook.");
  }
  return doc;
}

function getElementsLocal(root: Document | Element, localName: string): Element[] {
  const all = root.getElementsByTagName("*");
  const out: Element[] = [];
  for (let i = 0; i < all.length; i += 1) {
    const el = all[i];
    const elLocal = el.localName || el.nodeName.replace(/^.*:/, "");
    if (elLocal === localName) out.push(el);
  }
  return out;
}

function getAttr(el: Element, name: string): string | null {
  return el.getAttribute(name);
}

function normalizeCellValue(val: CellValue): string {
  if (val === null || val === undefined) return "";
  return String(val).trim();
}

function parseDateValue(val: CellValue): string | null {
  if (val === null) return null;
  if (typeof val === "number") {
    return excelSerialToIsoDate(val);
  }
  const s = String(val).trim();
  if (s === "") return null;
  if (isValidIsoDate(s)) return s;
  if (/^\d{5}(\.\d+)?$/.test(s)) {
    return excelSerialToIsoDate(Number(s));
  }
  return null;
}

function parseWorkbookAndSheets(
  workbookXml: string,
  relsXml: string,
  sharedStringsXml: string | null,
  sheetXmls: Map<string, string>,
  customParser?: (s: string) => Document
): { sheetNames: string[]; sheets: Map<string, ParsedWorksheet> } {
  const wbDoc = parseXmlDoc(workbookXml, customParser);
  const relsDoc = parseXmlDoc(relsXml, customParser);

  const relTargetMap = new Map<string, string>();
  for (const rel of getElementsLocal(relsDoc, "Relationship")) {
    const id = getAttr(rel, "Id");
    const target = getAttr(rel, "Target");
    if (id && target) {
      const normalized = target.replace(/^\/+/, "");
      relTargetMap.set(id, normalized.startsWith("xl/") ? normalized : `xl/${normalized}`);
    }
  }

  const sharedStrings: string[] = [];
  if (sharedStringsXml) {
    const ssDoc = parseXmlDoc(sharedStringsXml, customParser);
    for (const si of getElementsLocal(ssDoc, "si")) {
      const textParts = getElementsLocal(si, "t").map((t) => t.textContent ?? "");
      sharedStrings.push(textParts.join(""));
    }
  }

  const sheetNames: string[] = [];
  const sheets = new Map<string, ParsedWorksheet>();

  for (const sheetEl of getElementsLocal(wbDoc, "sheet")) {
    const name = getAttr(sheetEl, "name");
    const rId =
      getAttr(sheetEl, "r:id") ||
      getAttr(sheetEl, "id") ||
      sheetEl.getAttributeNS("http://schemas.openxmlformats.org/officeDocument/2006/relationships", "id");
    if (!name || !rId) continue;

    sheetNames.push(name);
    const targetPath = relTargetMap.get(rId);
    const sheetXml = targetPath ? sheetXmls.get(targetPath) : undefined;
    if (!sheetXml) {
      sheets.set(name, { rows: [], formulaCells: [] });
      continue;
    }

    const sDoc = parseXmlDoc(sheetXml, customParser);
    const rows: ParsedWorksheet["rows"] = [];
    const formulaCells: ParsedWorksheet["formulaCells"] = [];

    for (const rowEl of getElementsLocal(sDoc, "row")) {
      const rowNum = Number(getAttr(rowEl, "r") ?? rows.length + 1);
      const cellMap = new Map<number, CellValue>();
      let hasNonEmpty = false;

      for (const cEl of getElementsLocal(rowEl, "c")) {
        const ref = getAttr(cEl, "r") ?? "A1";
        const colIndex = colLettersToIndex(ref);
        const type = getAttr(cEl, "t") ?? "";

        const fEls = getElementsLocal(cEl, "f");
        if (fEls.length > 0) {
          formulaCells.push({ excelRow: rowNum, colIndex });
        }

        const vEl = getElementsLocal(cEl, "v")[0];
        let val: CellValue = null;

        if (type === "inlineStr") {
          const tEls = getElementsLocal(cEl, "t");
          const joined = tEls.map((t) => t.textContent ?? "").join("");
          val = joined === "" ? null : joined;
        } else if (type === "s" && vEl && vEl.textContent !== null) {
          const idx = Number(vEl.textContent);
          val = Number.isInteger(idx) && idx >= 0 && idx < sharedStrings.length ? sharedStrings[idx] : null;
        } else if (type === "b" && vEl && vEl.textContent !== null) {
          val = vEl.textContent === "1" || vEl.textContent.toUpperCase() === "TRUE";
        } else if (type === "str" && vEl) {
          val = vEl.textContent === "" ? null : (vEl.textContent ?? null);
        } else if (vEl && vEl.textContent !== null && vEl.textContent.trim() !== "") {
          const raw = vEl.textContent.trim();
          const num = Number(raw);
          val = Number.isFinite(num) ? num : raw;
        }

        if (val !== null) {
          hasNonEmpty = true;
          cellMap.set(colIndex, val);
        }
      }

      if (hasNonEmpty) {
        rows.push({ excelRow: rowNum, cells: cellMap });
      }
    }

    sheets.set(name, { rows, formulaCells });
  }

  return { sheetNames, sheets };
}

function makeEmptyReport(
  filename: string,
  fileSizeBytes: number,
  issues: ValidationIssue[],
  sheetNames: string[] = [],
  detectedScope: TemplateScope = "unknown"
): WorkbookValidationReport {
  const blocking = issues.filter((i) => i.severity === "error" || i.blocks_submission).length;
  const warnings = issues.filter((i) => i.severity === "warning").length;
  const info = issues.filter((i) => i.severity === "info").length;
  return {
    source_type: "EXCEL_UPLOAD",
    filename,
    file_size_bytes: fileSizeBytes,
    status: blocking > 0 ? "VALIDATION_FAILED" : "PREVIEW_READY",
    can_submit: false,
    detected_scope: detectedScope,
    detected_template_name:
      detectedScope === "subject_level"
        ? SUBJECT_LEVEL_TEMPLATE_CONTRACT.displayName
        : detectedScope === "semester_level"
        ? SEMESTER_LEVEL_TEMPLATE_CONTRACT.displayName
        : "Unrecognized Workbook",
    schema_version: "0.3.0-draft",
    template_version_cell: null,
    sheet_names: sheetNames,
    sheet_summaries: [],
    counts: {
      total_data_rows: 0,
      valid_rows: 0,
      invalid_rows: 0,
      blocking_errors: blocking,
      warnings,
      info,
    },
    issues: issues.slice(0, MAX_REPORTED_ISSUES),
    issues_truncated: issues.length > MAX_REPORTED_ISSUES,
    total_issue_count: issues.length,
    checked_at: new Date().toISOString(),
    parsing_mode: "browser_ooxml_preview",
  };
}

function validateEnum(
  enumKey: string,
  val: CellValue,
  sheetName: string,
  excelRow: number,
  field: string,
  studentRef: string | null,
  issues: ValidationIssue[]
): boolean {
  const s = normalizeCellValue(val);
  if (s === "") return true;
  const allowed = ALLOWED_ENUMS[enumKey];
  if (!allowed) return true;
  const match = enumKey === "bool" ? allowed.includes(s.toUpperCase()) : allowed.includes(s);
  if (!match) {
    issues.push({
      error_code: "SCHEMA_INVALID_ENUM",
      severity: "error",
      category: "SCHEMA",
      field_path: `${sheetName}.${field}`,
      sheet_name: sheetName,
      row_number: excelRow,
      student_reference: studentRef,
      message: `Invalid value '${s}' for '${field}'. Expected one of: ${allowed.join(", ")}.`,
      suggested_correction: `Select an approved dropdown value for '${field}' from the template.`,
      blocks_submission: true,
    });
    return false;
  }
  return true;
}

function safeStudentRef(raw: CellValue): string | null {
  const s = normalizeCellValue(raw);
  if (!s) return null;
  // Never echo email/phone-like identifiers in student_reference
  if (s.includes("@") || /^\+?\d[\d\s-]{8,}$/.test(s)) return null;
  return s.slice(0, 64);
}

function validateDataSheetRows(
  contract: SheetContract,
  parsed: ParsedWorksheet,
  headerIndex: Map<string, number>,
  issues: ValidationIssue[]
): {
  dataRowCount: number;
  validRowCount: number;
  invalidRowCount: number;
  previewRows: ParsedSheetSummary["preview_rows"];
} {
  const dataRows = parsed.rows.filter((r) => r.excelRow >= 2);
  const seenKeys = new Map<string, number>();
  const previewRows: ParsedSheetSummary["preview_rows"] = [];
  let validRowCount = 0;
  let invalidRowCount = 0;

  if (dataRows.length === 0) {
    if (!contract.required) {
      issues.push({
        error_code: "SHEET_EMPTY_OPTIONAL",
        severity: "warning",
        category: "SHEET",
        field_path: null,
        sheet_name: contract.name,
        row_number: null,
        student_reference: null,
        message: `Optional sheet '${contract.name}' contains headers only (0 data rows).`,
        suggested_correction: "Leave empty if not applicable, or populate rows before final institutional submission.",
        blocks_submission: false,
      });
    } else {
      issues.push({
        error_code: "SCHEMA_REQUIRED_FIELD_MISSING",
        severity: "warning",
        category: "SCHEMA",
        field_path: contract.name,
        sheet_name: contract.name,
        row_number: null,
        student_reference: null,
        message: `Required data sheet '${contract.name}' currently has 0 data rows.`,
        suggested_correction: "Populate student records in this sheet before institutional upload.",
        blocks_submission: false,
      });
    }
    return { dataRowCount: 0, validRowCount: 0, invalidRowCount: 0, previewRows };
  }

  const getVal = (row: ParsedWorksheet["rows"][number], col: string): CellValue => {
    const idx = headerIndex.get(col);
    if (idx === undefined) return null;
    return row.cells.get(idx) ?? null;
  };

  for (const row of dataRows) {
    const beforeCount = issues.length;
    const studentRef = safeStudentRef(getVal(row, "anonymous_student_id"));

    // Preview snapshot (first N rows)
    if (previewRows.length < MAX_PREVIEW_ROWS_PER_SHEET) {
      const obj: Record<string, CellValue> = {};
      for (const h of contract.headers) {
        if (headerIndex.has(h)) {
          obj[h] = getVal(row, h);
        }
      }
      previewRows.push({ excel_row: row.excelRow, values: obj });
    }

    // 1. Required fields present
    for (const reqField of contract.requiredFields) {
      if (!headerIndex.has(reqField)) continue;
      const v = getVal(row, reqField);
      if (v === null || String(v).trim() === "") {
        issues.push({
          error_code: "SCHEMA_REQUIRED_FIELD_MISSING",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.${reqField}`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `Required field '${reqField}' is blank on row ${row.excelRow}.`,
          suggested_correction: `Enter a valid value for '${reqField}'.`,
          blocks_submission: true,
        });
      }
    }

    // 2. PII pattern check on anonymous_student_id (basic email/phone guard)
    const rawId = normalizeCellValue(getVal(row, "anonymous_student_id"));
    if (rawId && (rawId.includes("@") || /^\+?\d[\d\s-]{9,}$/.test(rawId))) {
      issues.push({
        error_code: "PRIV_PII_DETECTED",
        severity: "error",
        category: "PRIVACY",
        field_path: `${contract.name}.anonymous_student_id`,
        sheet_name: contract.name,
        row_number: row.excelRow,
        student_reference: null,
        message: `Identifier on row ${row.excelRow} resembles a personal email or phone number.`,
        suggested_correction: "Replace with an institution-issued pseudonymous anonymous_student_id token.",
        blocks_submission: true,
      });
    }

    // 3. Duplicate natural key inside workbook
    if (contract.naturalKey && contract.naturalKey.every((k) => headerIndex.has(k))) {
      const keyParts = contract.naturalKey.map((k) => normalizeCellValue(getVal(row, k)));
      if (keyParts.every((p) => p !== "")) {
        const keyStr = keyParts.join("||");
        const prevRow = seenKeys.get(keyStr);
        if (prevRow !== undefined) {
          issues.push({
            error_code: "DUP_INTRA_BATCH_KEY",
            severity: "error",
            category: "DUPLICATE",
            field_path: `${contract.name}.(${contract.naturalKey.join(",")})`,
            sheet_name: contract.name,
            row_number: row.excelRow,
            student_reference: studentRef,
            message: `Duplicate record key on row ${row.excelRow} (already appears on row ${prevRow}).`,
            suggested_correction: "Remove the duplicate row or increment attempt_seq / outcome_revision_seq if this is a distinct attempt or revision.",
            blocks_submission: true,
          });
        } else {
          seenKeys.set(keyStr, row.excelRow);
        }
      }
    }

    // 4. Sheet-specific academic, enum, numeric, and date checks
    if (contract.name === "Assessment_Marks") {
      const status = normalizeCellValue(getVal(row, "attempt_status"));
      const rawScore = getVal(row, "raw_score");
      const maxScore = getVal(row, "max_score_at_entry");
      const attemptSeq = getVal(row, "attempt_seq");
      const isRetake = normalizeCellValue(getVal(row, "is_retake")).toUpperCase();
      const submitted = getVal(row, "submitted_date");
      const graded = getVal(row, "graded_date");
      const retakeDate = getVal(row, "retake_date");

      validateEnum("attempt_status", status, contract.name, row.excelRow, "attempt_status", studentRef, issues);
      validateEnum("bool", getVal(row, "is_initial_attempt"), contract.name, row.excelRow, "is_initial_attempt", studentRef, issues);
      validateEnum("bool", getVal(row, "is_retake"), contract.name, row.excelRow, "is_retake", studentRef, issues);

      const seqNum = attemptSeq !== null ? Number(attemptSeq) : NaN;
      if (attemptSeq !== null && (!Number.isInteger(seqNum) || seqNum < 1)) {
        issues.push({
          error_code: "SCHEMA_VALUE_OUT_OF_RANGE",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.attempt_seq`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `attempt_seq ('${String(attemptSeq)}') must be a whole number >= 1.`,
          suggested_correction: "Enter 1 for the initial attempt or sequential integer (>= 2) for retakes.",
          blocks_submission: true,
        });
      }

      const maxNum = maxScore !== null ? Number(maxScore) : NaN;
      if (maxScore !== null && (!Number.isFinite(maxNum) || maxNum <= 0)) {
        issues.push({
          error_code: "SCHEMA_VALUE_OUT_OF_RANGE",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.max_score_at_entry`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `max_score_at_entry ('${String(maxScore)}') must be greater than 0.`,
          suggested_correction: "Enter the positive maximum score for this assessment component.",
          blocks_submission: true,
        });
      }

      if (status === "scored") {
        if (rawScore === null || String(rawScore).trim() === "") {
          issues.push({
            error_code: "SCHEMA_CONDITIONAL_REQUIRED",
            severity: "error",
            category: "SCHEMA",
            field_path: `${contract.name}.raw_score`,
            sheet_name: contract.name,
            row_number: row.excelRow,
            student_reference: studentRef,
            message: "raw_score is required when attempt_status is 'scored'.",
            suggested_correction: "Enter a score between 0 and max_score_at_entry, or update attempt_status.",
            blocks_submission: true,
          });
        } else {
          const sNum = Number(rawScore);
          if (!Number.isFinite(sNum)) {
            issues.push({
              error_code: "SCHEMA_INVALID_FORMAT",
              severity: "error",
              category: "SCHEMA",
              field_path: `${contract.name}.raw_score`,
              sheet_name: contract.name,
              row_number: row.excelRow,
              student_reference: studentRef,
              message: `raw_score ('${String(rawScore)}') is not a valid number.`,
              suggested_correction: "Enter a numeric score (0 is allowed).",
              blocks_submission: true,
            });
          } else if (sNum < 0) {
            issues.push({
              error_code: "SCHEMA_VALUE_OUT_OF_RANGE",
              severity: "error",
              category: "SCHEMA",
              field_path: `${contract.name}.raw_score`,
              sheet_name: contract.name,
              row_number: row.excelRow,
              student_reference: studentRef,
              message: `raw_score (${sNum}) cannot be negative.`,
              suggested_correction: "Enter a score >= 0.",
              blocks_submission: true,
            });
          } else if (Number.isFinite(maxNum) && maxNum > 0 && sNum > maxNum) {
            issues.push({
              error_code: "ACAD_SCORE_EXCEEDS_MAX",
              severity: "error",
              category: "ACADEMIC",
              field_path: `${contract.name}.raw_score`,
              sheet_name: contract.name,
              row_number: row.excelRow,
              student_reference: studentRef,
              message: `raw_score (${sNum}) exceeds max_score_at_entry (${maxNum}).`,
              suggested_correction: `Enter a score between 0 and ${maxNum}, or verify max_score_at_entry.`,
              blocks_submission: true,
            });
          }
        }
      } else if (status && rawScore !== null && String(rawScore).trim() !== "") {
        issues.push({
          error_code: "ACAD_SCORE_ON_NON_SCORED_STATUS",
          severity: "error",
          category: "ACADEMIC",
          field_path: `${contract.name}.raw_score`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `raw_score must be blank when attempt_status is '${status}'.`,
          suggested_correction: "Clear raw_score or change attempt_status to 'scored'.",
          blocks_submission: true,
        });
      }

      const subIso = parseDateValue(submitted);
      const grdIso = parseDateValue(graded);
      const retIso = parseDateValue(retakeDate);
      if (submitted !== null && String(submitted).trim() !== "" && !subIso) {
        issues.push({
          error_code: "SCHEMA_INVALID_DATE",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.submitted_date`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `Invalid submitted_date ('${String(submitted)}').`,
          suggested_correction: "Use a valid YYYY-MM-DD calendar date.",
          blocks_submission: true,
        });
      }
      if (graded !== null && String(graded).trim() !== "" && !grdIso) {
        issues.push({
          error_code: "SCHEMA_INVALID_DATE",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.graded_date`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `Invalid graded_date ('${String(graded)}').`,
          suggested_correction: "Use a valid YYYY-MM-DD calendar date.",
          blocks_submission: true,
        });
      }
      if (retakeDate !== null && String(retakeDate).trim() !== "" && !retIso) {
        issues.push({
          error_code: "SCHEMA_INVALID_DATE",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.retake_date`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `Invalid retake_date ('${String(retakeDate)}').`,
          suggested_correction: "Use a valid YYYY-MM-DD calendar date.",
          blocks_submission: true,
        });
      }
      if (isRetake === "TRUE" && !retIso) {
        issues.push({
          error_code: "SCHEMA_CONDITIONAL_REQUIRED",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.retake_date`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: "retake_date is required when is_retake is TRUE.",
          suggested_correction: "Provide the valid retake date (YYYY-MM-DD).",
          blocks_submission: true,
        });
      }
      if (subIso && grdIso && grdIso < subIso) {
        issues.push({
          error_code: "TEMP_REVERSED_DATE_RANGE",
          severity: "error",
          category: "TEMPORAL",
          field_path: `${contract.name}.graded_date`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `graded_date (${grdIso}) is earlier than submitted_date (${subIso}).`,
          suggested_correction: "Ensure graded_date is on or after submitted_date.",
          blocks_submission: true,
        });
      }
      if (status === "scored" && !grdIso) {
        issues.push({
          error_code: "TEMP_MISSING_GRADED_AT_EXCLUDED",
          severity: "warning",
          category: "TEMPORAL",
          field_path: `${contract.name}.graded_date`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: "graded_date is blank for a scored record; active cutoff snapshots exclude unverified grading dates.",
          suggested_correction: "Add the verified grading date if known.",
          blocks_submission: false,
        });
      }
    } else if (contract.name === "Attendance_Snapshots") {
      validateEnum("checkpoint_code", getVal(row, "checkpoint_code"), contract.name, row.excelRow, "checkpoint_code", studentRef, issues);
      validateEnum("attendance_scope", getVal(row, "attendance_scope"), contract.name, row.excelRow, "attendance_scope", studentRef, issues);
      validateEnum("condonation_status", getVal(row, "condonation_status"), contract.name, row.excelRow, "condonation_status", studentRef, issues);
      validateEnum("attendance_data_status", getVal(row, "attendance_data_status"), contract.name, row.excelRow, "attendance_data_status", studentRef, issues);

      const condRaw = getVal(row, "classes_conducted");
      const attRaw = getVal(row, "classes_attended");
      const leaveRaw = getVal(row, "classes_approved_leave");
      const pctRaw = getVal(row, "attendance_pct_raw");
      const cond = condRaw !== null && String(condRaw).trim() !== "" ? Number(condRaw) : null;
      const att = attRaw !== null && String(attRaw).trim() !== "" ? Number(attRaw) : null;
      const leave = leaveRaw !== null && String(leaveRaw).trim() !== "" ? Number(leaveRaw) : null;

      if (cond !== null && (!Number.isInteger(cond) || cond < 0)) {
        issues.push({
          error_code: "SCHEMA_VALUE_OUT_OF_RANGE",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.classes_conducted`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `classes_conducted ('${String(condRaw)}') must be a non-negative integer.`,
          suggested_correction: "Enter a whole number >= 0 (0 is allowed if classes have not begun).",
          blocks_submission: true,
        });
      }
      if (att !== null && (!Number.isInteger(att) || att < 0)) {
        issues.push({
          error_code: "SCHEMA_VALUE_OUT_OF_RANGE",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.classes_attended`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `classes_attended ('${String(attRaw)}') must be a non-negative integer.`,
          suggested_correction: "Enter a whole number >= 0.",
          blocks_submission: true,
        });
      }
      if (cond !== null && att !== null && Number.isInteger(cond) && Number.isInteger(att) && att > cond) {
        issues.push({
          error_code: "ACAD_ATTENDANCE_INCONSISTENT",
          severity: "error",
          category: "ACADEMIC",
          field_path: `${contract.name}.classes_attended`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `classes_attended (${att}) exceeds classes_conducted (${cond}).`,
          suggested_correction: "Ensure classes_attended <= classes_conducted.",
          blocks_submission: true,
        });
      }
      if (cond !== null && att !== null && leave !== null && leave > cond - att) {
        issues.push({
          error_code: "ACAD_ATTENDANCE_INCONSISTENT",
          severity: "error",
          category: "ACADEMIC",
          field_path: `${contract.name}.classes_approved_leave`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `classes_approved_leave (${leave}) exceeds missed classes (${cond - att}).`,
          suggested_correction: "Ensure approved leave does not exceed conducted minus attended.",
          blocks_submission: true,
        });
      }
      if (pctRaw !== null && String(pctRaw).trim() !== "") {
        const pct = Number(pctRaw);
        if (!Number.isFinite(pct) || pct < 0 || pct > 100) {
          issues.push({
            error_code: "SCHEMA_VALUE_OUT_OF_RANGE",
            severity: "error",
            category: "SCHEMA",
            field_path: `${contract.name}.attendance_pct_raw`,
            sheet_name: contract.name,
            row_number: row.excelRow,
            student_reference: studentRef,
            message: `attendance_pct_raw ('${String(pctRaw)}') must be between 0 and 100.`,
            suggested_correction: "Enter a percentage from 0 to 100 or leave blank.",
            blocks_submission: true,
          });
        }
      }
      const pStart = parseDateValue(getVal(row, "period_start_date"));
      const asOf = parseDateValue(getVal(row, "as_of_date"));
      if (getVal(row, "as_of_date") !== null && !asOf) {
        issues.push({
          error_code: "SCHEMA_INVALID_DATE",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.as_of_date`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `Invalid as_of_date ('${String(getVal(row, "as_of_date"))}').`,
          suggested_correction: "Use a valid YYYY-MM-DD calendar date.",
          blocks_submission: true,
        });
      }
      if (pStart && asOf && pStart > asOf) {
        issues.push({
          error_code: "TEMP_REVERSED_DATE_RANGE",
          severity: "error",
          category: "TEMPORAL",
          field_path: `${contract.name}.period_start_date`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `period_start_date (${pStart}) is later than as_of_date (${asOf}).`,
          suggested_correction: "Ensure period_start_date <= as_of_date.",
          blocks_submission: true,
        });
      }
      if (normalizeCellValue(getVal(row, "condonation_status")) === "unknown") {
        issues.push({
          error_code: "TEMP_UNKNOWN_CONDONATION_EXCLUDED",
          severity: "warning",
          category: "TEMPORAL",
          field_path: `${contract.name}.condonation_status`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: "condonation_status is 'unknown'; active cutoff snapshots exclude rows with unverified condonation provenance.",
          suggested_correction: "Confirm whether counts are raw_pre_condonation or condoned_adjusted.",
          blocks_submission: false,
        });
      }
    } else if (contract.name === "Assessment_Components") {
      validateEnum("category", getVal(row, "category"), contract.name, row.excelRow, "category", null, issues);
      validateEnum("aggregation_rule", getVal(row, "aggregation_rule"), contract.name, row.excelRow, "aggregation_rule", null, issues);
      const maxS = getVal(row, "max_score");
      if (maxS !== null && (!Number.isFinite(Number(maxS)) || Number(maxS) <= 0)) {
        issues.push({
          error_code: "SCHEMA_VALUE_OUT_OF_RANGE",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.max_score`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: null,
          message: `max_score ('${String(maxS)}') must be greater than 0.`,
          suggested_correction: "Provide a positive maximum score.",
          blocks_submission: true,
        });
      }
    } else if (contract.name === "Subjects_Offerings") {
      validateEnum("subject_type", getVal(row, "subject_type"), contract.name, row.excelRow, "subject_type", null, issues);
      validateEnum("curriculum_bucket", getVal(row, "curriculum_bucket"), contract.name, row.excelRow, "curriculum_bucket", null, issues);
      const credits = getVal(row, "credits");
      if (credits !== null && (!Number.isFinite(Number(credits)) || Number(credits) < 0)) {
        issues.push({
          error_code: "SCHEMA_VALUE_OUT_OF_RANGE",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.credits`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: null,
          message: `credits ('${String(credits)}') cannot be negative.`,
          suggested_correction: "Enter a non-negative credit value.",
          blocks_submission: true,
        });
      }
    } else if (contract.name === "Student_Enrollments") {
      validateEnum("entry_type", getVal(row, "entry_type"), contract.name, row.excelRow, "entry_type", studentRef, issues);
      validateEnum("enrollment_type", getVal(row, "enrollment_type"), contract.name, row.excelRow, "enrollment_type", studentRef, issues);
      validateEnum("prior_missing_reason", getVal(row, "prior_missing_reason"), contract.name, row.excelRow, "prior_missing_reason", studentRef, issues);
    } else if (contract.name === "Semester_Snapshot_Inputs") {
      validateEnum("checkpoint_code", getVal(row, "cutoff_checkpoint_code"), contract.name, row.excelRow, "cutoff_checkpoint_code", studentRef, issues);
      validateEnum("entry_type", getVal(row, "entry_type"), contract.name, row.excelRow, "entry_type", studentRef, issues);
      validateEnum("data_completeness_tier", getVal(row, "data_completeness_tier"), contract.name, row.excelRow, "data_completeness_tier", studentRef, issues);
      if (getVal(row, "cutoff_date") !== null && !parseDateValue(getVal(row, "cutoff_date"))) {
        issues.push({
          error_code: "SCHEMA_INVALID_DATE",
          severity: "error",
          category: "SCHEMA",
          field_path: `${contract.name}.cutoff_date`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `Invalid cutoff_date ('${String(getVal(row, "cutoff_date"))}').`,
          suggested_correction: "Use a valid YYYY-MM-DD calendar date.",
          blocks_submission: true,
        });
      }
    } else if (contract.name === "Final_Outcomes_TargetOnly") {
      validateEnum("outcome_type", getVal(row, "outcome_type"), contract.name, row.excelRow, "outcome_type", studentRef, issues);
      validateEnum("result_status", getVal(row, "result_status"), contract.name, row.excelRow, "result_status", studentRef, issues);
    } else if (contract.name === "Final_Semester_Outcomes") {
      validateEnum("outcome_event_type", getVal(row, "outcome_event_type"), contract.name, row.excelRow, "outcome_event_type", studentRef, issues);
      validateEnum("semester_result_status", getVal(row, "semester_result_status"), contract.name, row.excelRow, "semester_result_status", studentRef, issues);
      const reg = getVal(row, "credits_registered");
      const earned = getVal(row, "credits_earned");
      if (reg !== null && earned !== null && Number.isFinite(Number(reg)) && Number.isFinite(Number(earned)) && Number(earned) > Number(reg)) {
        issues.push({
          error_code: "ACAD_CREDITS_EXCEED_REGISTERED",
          severity: "error",
          category: "ACADEMIC",
          field_path: `${contract.name}.credits_earned`,
          sheet_name: contract.name,
          row_number: row.excelRow,
          student_reference: studentRef,
          message: `credits_earned (${earned}) exceeds credits_registered (${reg}).`,
          suggested_correction: "Verify registered and earned credit totals.",
          blocks_submission: true,
        });
      }
    }

    const rowErrors = issues.slice(beforeCount).some((i) => i.severity === "error");
    if (rowErrors) invalidRowCount += 1;
    else validRowCount += 1;
  }

  return { dataRowCount: dataRows.length, validRowCount, invalidRowCount, previewRows };
}

export async function inspectAndValidateXlsxBytes(
  filename: string,
  bytes: Uint8Array,
  options?: { xmlParser?: (xml: string) => Document }
): Promise<WorkbookValidationReport> {
  const issues: ValidationIssue[] = [];

  if (!/\.xlsx$/i.test(filename)) {
    issues.push({
      error_code: "FILE_UNSUPPORTED_TYPE",
      severity: "error",
      category: "FILE",
      field_path: null,
      sheet_name: null,
      row_number: null,
      student_reference: null,
      message: `Unsupported file extension for '${filename}'. Only .xlsx workbooks are accepted.`,
      suggested_correction: "Download an approved v0.3.1 .xlsx template and re-upload.",
      blocks_submission: true,
    });
    return makeEmptyReport(filename, bytes.byteLength, issues);
  }

  if (bytes.byteLength > MAX_UPLOAD_BYTES) {
    issues.push({
      error_code: "FILE_SIZE_OR_ZIP_LIMIT",
      severity: "error",
      category: "FILE",
      field_path: null,
      sheet_name: null,
      row_number: null,
      student_reference: null,
      message: `File size (${(bytes.byteLength / (1024 * 1024)).toFixed(2)} MB) exceeds the 15 MB limit.`,
      suggested_correction: "Split large historical exports into smaller batches under 15 MB.",
      blocks_submission: true,
    });
    return makeEmptyReport(filename, bytes.byteLength, issues);
  }

  let entries: ZipEntry[];
  try {
    entries = readZipCentralDirectory(bytes);
  } catch (err) {
    issues.push({
      error_code: "FILE_UNSUPPORTED_TYPE",
      severity: "error",
      category: "FILE",
      field_path: null,
      sheet_name: null,
      row_number: null,
      student_reference: null,
      message: err instanceof Error ? err.message : "Unable to read .xlsx archive.",
      suggested_correction: "Ensure the file is a valid, uncorrupted Microsoft Excel (.xlsx) workbook.",
      blocks_submission: true,
    });
    return makeEmptyReport(filename, bytes.byteLength, issues);
  }

  // Client-side ZIP expansion ratio & unsafe-content checks
  let totalUncompressed = 0;
  let totalCompressed = 0;
  for (const e of entries) {
    totalUncompressed += e.uncompressedSize;
    totalCompressed += e.compressedSize;
    const lower = e.name.toLowerCase();
    if (lower.includes("vbaproject") || lower.includes("externallinks/") || lower.includes("embeddings/")) {
      issues.push({
        error_code: "FILE_UNSAFE_CONTENT",
        severity: "error",
        category: "FILE",
        field_path: e.name,
        sheet_name: null,
        row_number: null,
        student_reference: null,
        message: `Workbook contains disallowed content ('${e.name}'). Macros, external links, and embedded objects are forbidden.`,
        suggested_correction: "Save a clean .xlsx copy using the approved v0.3.1 template without macros or links.",
        blocks_submission: true,
      });
    }
  }
  if (totalCompressed > 0 && totalUncompressed / totalCompressed > MAX_ZIP_EXPANSION_RATIO) {
    issues.push({
      error_code: "FILE_SIZE_OR_ZIP_LIMIT",
      severity: "error",
      category: "FILE",
      field_path: null,
      sheet_name: null,
      row_number: null,
      student_reference: null,
      message: `Workbook decompression ratio exceeds the safe limit (${MAX_ZIP_EXPANSION_RATIO}x).`,
      suggested_correction: "Re-export the file using an approved template. Large compressed archives are blocked.",
      blocks_submission: true,
    });
  }
  if (issues.length > 0) {
    return makeEmptyReport(filename, bytes.byteLength, issues);
  }

  const entryMap = new Map(entries.map((e) => [e.name, e]));
  const wbEntry = entryMap.get("xl/workbook.xml");
  const relsEntry = entryMap.get("xl/_rels/workbook.xml.rels");
  if (!wbEntry || !relsEntry) {
    issues.push({
      error_code: "FILE_UNSUPPORTED_TYPE",
      severity: "error",
      category: "FILE",
      field_path: null,
      sheet_name: null,
      row_number: null,
      student_reference: null,
      message: "Workbook is missing required OOXML metadata (xl/workbook.xml or relationships).",
      suggested_correction: "Upload a valid .xlsx workbook generated from an approved v0.3.1 template.",
      blocks_submission: true,
    });
    return makeEmptyReport(filename, bytes.byteLength, issues);
  }

  let parsedWorkbook: { sheetNames: string[]; sheets: Map<string, ParsedWorksheet> };
  try {
    const decoder = new TextDecoder("utf-8");
    const wbXml = decoder.decode(await extractZipEntryBytes(bytes, wbEntry));
    const relsXml = decoder.decode(await extractZipEntryBytes(bytes, relsEntry));
    const ssEntry = entryMap.get("xl/sharedStrings.xml");
    const ssXml = ssEntry ? decoder.decode(await extractZipEntryBytes(bytes, ssEntry)) : null;

    const sheetXmls = new Map<string, string>();
    for (const e of entries) {
      if (/^xl\/worksheets\/[^/]+\.xml$/i.test(e.name)) {
        sheetXmls.set(e.name, decoder.decode(await extractZipEntryBytes(bytes, e)));
      }
    }
    parsedWorkbook = parseWorkbookAndSheets(wbXml, relsXml, ssXml, sheetXmls, options?.xmlParser);
  } catch (err) {
    issues.push({
      error_code: "FILE_UNSUPPORTED_TYPE",
      severity: "error",
      category: "FILE",
      field_path: null,
      sheet_name: null,
      row_number: null,
      student_reference: null,
      message: err instanceof Error ? err.message : "Failed to parse .xlsx XML content.",
      suggested_correction: "Re-save the workbook in Excel or use the official v0.3.1 template.",
      blocks_submission: true,
    });
    return makeEmptyReport(filename, bytes.byteLength, issues);
  }

  const { sheetNames, sheets } = parsedWorkbook;
  const hasSubjectSig = SUBJECT_SIGNATURE_SHEETS.some((s) => sheetNames.includes(s));
  const hasSemesterSig = SEMESTER_SIGNATURE_SHEETS.some((s) => sheetNames.includes(s));

  if (hasSubjectSig && hasSemesterSig) {
    issues.push({
      error_code: "FILE_MIXED_SCOPE",
      severity: "error",
      category: "FILE",
      field_path: null,
      sheet_name: null,
      row_number: null,
      student_reference: null,
      message: "Workbook mixes subject-level and semester-level sheets in the same file.",
      suggested_correction: "Upload Subject-Level and Semester-Level historical templates separately.",
      blocks_submission: true,
    });
    return makeEmptyReport(filename, bytes.byteLength, issues, sheetNames);
  }

  const contract: TemplateContract | null = hasSubjectSig
    ? SUBJECT_LEVEL_TEMPLATE_CONTRACT
    : hasSemesterSig
    ? SEMESTER_LEVEL_TEMPLATE_CONTRACT
    : null;

  if (!contract) {
    issues.push({
      error_code: "FILE_TEMPLATE_UNRECOGNIZED",
      severity: "error",
      category: "FILE",
      field_path: null,
      sheet_name: null,
      row_number: null,
      student_reference: null,
      message: `Unrecognized workbook structure. Found sheets: ${sheetNames.join(", ") || "(none)"}.`,
      suggested_correction: "Use Subject_Level_Historical_Template_v0.3.1.xlsx or Semester_Level_Historical_Template_v0.3.1.xlsx.",
      blocks_submission: true,
    });
    return makeEmptyReport(filename, bytes.byteLength, issues, sheetNames);
  }

  // Check unexpected extra sheets
  const allowedSheetSet = new Set(contract.sheets.map((s) => s.name));
  for (const actualName of sheetNames) {
    if (!allowedSheetSet.has(actualName)) {
      issues.push({
        error_code: "SHEET_UNEXPECTED",
        severity: "error",
        category: "SHEET",
        field_path: null,
        sheet_name: actualName,
        row_number: null,
        student_reference: null,
        message: `Unexpected worksheet '${actualName}' is not part of ${contract.displayName}.`,
        suggested_correction: "Remove scratch tabs or personal-data sheets before uploading.",
        blocks_submission: true,
      });
    }
  }

  // Extract template_version from Metadata sheet if present
  let templateVersionCell: string | null = null;
  const metaSheet = sheets.get("Metadata");
  if (metaSheet) {
    for (const row of metaSheet.rows) {
      if (row.excelRow < 2) continue;
      const key = normalizeCellValue(row.cells.get(0) ?? null);
      if (key === "template_version") {
        const val = normalizeCellValue(row.cells.get(1) ?? null);
        templateVersionCell = val || null;
      }
    }
    if (templateVersionCell && templateVersionCell !== contract.templateVersion) {
      issues.push({
        error_code: "FILE_TEMPLATE_UNRECOGNIZED",
        severity: "warning",
        category: "FILE",
        field_path: "Metadata.template_version",
        sheet_name: "Metadata",
        row_number: null,
        student_reference: null,
        message: `Metadata template_version is '${templateVersionCell}', expected '${contract.templateVersion}'.`,
        suggested_correction: `Confirm this workbook matches the approved v${contract.templateVersion} contract.`,
        blocks_submission: false,
      });
    }
  }

  // Validate each contract sheet
  const sheetSummaries: ParsedSheetSummary[] = [];
  let totalDataRows = 0;
  let totalValidRows = 0;
  let totalInvalidRows = 0;

  for (const sc of contract.sheets) {
    const parsed = sheets.get(sc.name);
    if (!parsed) {
      if (sc.required) {
        issues.push({
          error_code: "SHEET_MISSING",
          severity: "error",
          category: "SHEET",
          field_path: null,
          sheet_name: sc.name,
          row_number: null,
          student_reference: null,
          message: `Required worksheet '${sc.name}' is missing.`,
          suggested_correction: `Restore the '${sc.name}' sheet from ${contract.downloadFilename}.`,
          blocks_submission: true,
        });
      }
      sheetSummaries.push({
        sheet_name: sc.name,
        present: false,
        required: sc.required,
        is_data_sheet: sc.isDataSheet,
        expected_headers: sc.headers,
        actual_headers: [],
        missing_headers: sc.headers,
        unexpected_headers: [],
        data_row_count: 0,
        valid_row_count: 0,
        invalid_row_count: 0,
        preview_rows: [],
      });
      continue;
    }

    // Disallow formula cells in data sheets
    if (sc.isDataSheet && parsed.formulaCells.length > 0) {
      for (const f of parsed.formulaCells.slice(0, 10)) {
        issues.push({
          error_code: "FILE_FORMULAS_NOT_ALLOWED",
          severity: "error",
          category: "FILE",
          field_path: null,
          sheet_name: sc.name,
          row_number: f.excelRow,
          student_reference: null,
          message: `Formula cell detected in '${sc.name}' row ${f.excelRow}. Formulas are not permitted in uploaded data sheets.`,
          suggested_correction: "Paste values only before uploading.",
          blocks_submission: true,
        });
      }
    }

    // Header row validation for data sheets and Metadata
    const headerRow = parsed.rows.find((r) => r.excelRow === 1);
    const actualHeaders: string[] = [];
    const headerIndex = new Map<string, number>();
    if (headerRow) {
      const sortedCols = Array.from(headerRow.cells.keys()).sort((a, b) => a - b);
      for (const colIdx of sortedCols) {
        const h = normalizeCellValue(headerRow.cells.get(colIdx) ?? null);
        if (h) {
          actualHeaders.push(h);
          headerIndex.set(h, colIdx);
        }
      }
    }

    let missingHeaders: string[] = [];
    let unexpectedHeaders: string[] = [];

    if (sc.headers.length > 0) {
      const expectedSet = new Set(sc.headers);
      missingHeaders = sc.headers.filter((h) => !headerIndex.has(h));
      unexpectedHeaders = actualHeaders.filter((h) => !expectedSet.has(h));

      for (const mh of missingHeaders) {
        issues.push({
          error_code: "COLUMN_MISSING",
          severity: "error",
          category: "SCHEMA",
          field_path: `${sc.name}.${mh}`,
          sheet_name: sc.name,
          row_number: 1,
          student_reference: null,
          message: `Required header column '${mh}' is missing from '${sc.name}'.`,
          suggested_correction: `Add or restore column '${mh}' in row 1 matching ${contract.downloadFilename}.`,
          blocks_submission: true,
        });
      }
      for (const uh of unexpectedHeaders) {
        if (FORBIDDEN_PII_HEADER_PATTERN.test(uh)) {
          issues.push({
            error_code: "PRIV_PII_COLUMN_FORBIDDEN",
            severity: "error",
            category: "PRIVACY",
            field_path: `${sc.name}.${uh}`,
            sheet_name: sc.name,
            row_number: 1,
            student_reference: null,
            message: `Forbidden personal-identifier column '${uh}' detected in '${sc.name}'.`,
            suggested_correction: "Remove personal identifiers (names, emails, phones, roll numbers, Aadhaar) and use anonymous_student_id only.",
            blocks_submission: true,
          });
        } else {
          issues.push({
            error_code: "COLUMN_UNEXPECTED",
            severity: "error",
            category: "SCHEMA",
            field_path: `${sc.name}.${uh}`,
            sheet_name: sc.name,
            row_number: 1,
            student_reference: null,
            message: `Unexpected header column '${uh}' found in '${sc.name}'.`,
            suggested_correction: "Remove extra columns or rename modified headers back to the approved template header.",
            blocks_submission: true,
          });
        }
      }
    }

    let dataRowCount = 0;
    let validRowCount = 0;
    let invalidRowCount = 0;
    let previewRows: ParsedSheetSummary["preview_rows"] = [];

    if (sc.isDataSheet) {
      const res = validateDataSheetRows(sc, parsed, headerIndex, issues);
      dataRowCount = res.dataRowCount;
      validRowCount = res.validRowCount;
      invalidRowCount = res.invalidRowCount;
      previewRows = res.previewRows;
      totalDataRows += dataRowCount;
      totalValidRows += validRowCount;
      totalInvalidRows += invalidRowCount;
    }

    sheetSummaries.push({
      sheet_name: sc.name,
      present: true,
      required: sc.required,
      is_data_sheet: sc.isDataSheet,
      expected_headers: sc.headers,
      actual_headers: actualHeaders,
      missing_headers: missingHeaders,
      unexpected_headers: unexpectedHeaders,
      data_row_count: dataRowCount,
      valid_row_count: validRowCount,
      invalid_row_count: invalidRowCount,
      preview_rows: previewRows,
    });
  }

  // Informational reminder about backend checks
  issues.push({
    error_code: "SYS_CLIENT_PREVIEW_ONLY",
    severity: "info",
    category: "SYSTEM",
    field_path: null,
    sheet_name: null,
    row_number: null,
    student_reference: null,
    message:
      "Browser preview validated file structure, sheets, headers, core formats, ranges, and intra-file duplicates only. No records were saved.",
    suggested_correction:
      "Full institutional checks (tenant authorization, regulation checksum, UUID foreign-key resolution, persisted max_score mismatch, and database commit) require backend integration.",
    blocks_submission: false,
  });

  const blocking = issues.filter((i) => i.severity === "error" || i.blocks_submission).length;
  const warnings = issues.filter((i) => i.severity === "warning").length;
  const info = issues.filter((i) => i.severity === "info").length;

  return {
    source_type: "EXCEL_UPLOAD",
    filename,
    file_size_bytes: bytes.byteLength,
    status: blocking > 0 ? "VALIDATION_FAILED" : "PREVIEW_READY",
    can_submit: false,
    detected_scope: contract.scope,
    detected_template_name: contract.displayName,
    schema_version: contract.schemaVersion,
    template_version_cell: templateVersionCell,
    sheet_names: sheetNames,
    sheet_summaries: sheetSummaries,
    counts: {
      total_data_rows: totalDataRows,
      valid_rows: totalValidRows,
      invalid_rows: totalInvalidRows,
      blocking_errors: blocking,
      warnings,
      info,
    },
    issues: issues.slice(0, MAX_REPORTED_ISSUES),
    issues_truncated: issues.length > MAX_REPORTED_ISSUES,
    total_issue_count: issues.length,
    checked_at: new Date().toISOString(),
    parsing_mode: "browser_ooxml_preview",
  };
}

export async function inspectXlsxFile(file: File): Promise<WorkbookValidationReport> {
  if (file.size > MAX_UPLOAD_BYTES) {
    return makeEmptyReport(file.name, file.size, [
      {
        error_code: "FILE_SIZE_OR_ZIP_LIMIT",
        severity: "error",
        category: "FILE",
        field_path: null,
        sheet_name: null,
        row_number: null,
        student_reference: null,
        message: `File size (${(file.size / (1024 * 1024)).toFixed(2)} MB) exceeds the 15 MB limit.`,
        suggested_correction: "Split large historical exports into smaller batches under 15 MB.",
        blocks_submission: true,
      },
    ]);
  }
  const buffer = await file.arrayBuffer();
  return inspectAndValidateXlsxBytes(file.name, new Uint8Array(buffer));
}
