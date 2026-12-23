import { useRef, useState, type DragEvent } from "react";
import { Download, FileSpreadsheet, Loader2, Sparkles, UploadCloud } from "lucide-react";
import { api } from "../../api/client";

interface ExcelDropzoneProps {
  busy: boolean;
  onFileSelected: (file: File) => void;
  onLoadDemo: (variant: "valid" | "custom_headers" | "errors") => void;
}

export function ExcelDropzone({ busy, onFileSelected, onLoadDemo }: ExcelDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (busy) return;
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) onFileSelected(dropped);
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Upload Student Academic Records</h2>
          <p className="text-xs text-slate-500">
            Upload an <code className="font-mono text-slate-700">.xlsx</code> workbook. Data is validated before any ML prediction runs.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a
            href={api.getSampleDownloadUrl("valid")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Sample Template (.xlsx)
          </a>
        </div>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!busy) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        onClick={() => !busy && inputRef.current?.click()}
        className={`group flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition-all ${
          dragging
            ? "border-indigo-500 bg-indigo-50/70"
            : "border-slate-300/90 bg-slate-50/60 hover:border-indigo-400 hover:bg-indigo-50/30"
        } ${busy ? "pointer-events-none opacity-70" : ""}`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".xlsx,.xls,.csv"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onFileSelected(f);
            e.target.value = "";
          }}
        />
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-indigo-100 text-indigo-600 transition-transform group-hover:scale-105">
          {busy ? <Loader2 className="h-6 w-6 animate-spin" /> : <UploadCloud className="h-6 w-6" />}
        </div>
        <p className="text-sm font-semibold text-slate-800">
          {busy ? "Validating workbook..." : "Drag & drop your Excel file here, or click to browse"}
        </p>
        <p className="mt-1 text-xs text-slate-500">
          Accepts <span className="font-medium text-slate-700">.xlsx</span> up to 10 MB · Auto-checks columns, duplicate IDs, missing values, score &amp; attendance ranges
        </p>
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3.5">
        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500">
          <Sparkles className="h-3.5 w-3.5 text-amber-500" />
          Try built-in synthetic demo files:
        </span>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => onLoadDemo("valid")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" />
            Demo Cohort (60 rows)
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onLoadDemo("custom_headers")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            Alias Headers Demo
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onLoadDemo("errors")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-100 disabled:opacity-50"
          >
            Error-Check Demo
          </button>
        </div>
      </div>
    </div>
  );
}

