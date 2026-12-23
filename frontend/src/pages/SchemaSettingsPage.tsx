import { useEffect, useState } from "react";
import { CheckCircle2, RotateCcw, Save } from "lucide-react";
import { api } from "../api/client";
import type { AcademicSchemaConfig, SchemaColumnConfig } from "../types/api";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";

export function SchemaSettingsPage() {
  const [schema, setSchema] = useState<AcademicSchemaConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  useEffect(() => {
    api
      .getSchema()
      .then(setSchema)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load schema config."))
      .finally(() => setLoading(false));
  }, []);

  const updateCol = (index: number, patch: Partial<SchemaColumnConfig>) => {
    if (!schema) return;
    const nextCols = [...schema.columns];
    nextCols[index] = { ...nextCols[index], ...patch };
    setSchema({ ...schema, columns: nextCols });
    setSavedNotice(null);
  };

  const handleSave = async () => {
    if (!schema) return;
    setError(null);
    setSavedNotice(null);
    setSaving(true);
    try {
      const updated = await api.updateSchema(schema);
      setSchema(updated);
      setSavedNotice("Academic schema configuration saved and active for subsequent Excel uploads.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save schema.");
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    if (!window.confirm("Reset academic data schema back to default config/academic_schema.json?")) return;
    setError(null);
    setSaving(true);
    try {
      const reset = await api.resetSchema();
      setSchema(reset);
      setSavedNotice("Schema restored to defaults.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to reset schema.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingState message="Loading configurable academic schema..." />;
  if (!schema) return <ErrorBanner message={error || "Schema unavailable."} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Configurable Academic Data Schema</h1>
          <p className="mt-1 text-sm text-slate-500">
            Customize column aliases, required flags, and institution-specific score/GPA/attendance ranges. Raw values outside the model scale are automatically normalized before prediction.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={saving}
            onClick={handleReset}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Defaults
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={handleSave}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? "Saving..." : "Save Schema"}
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}
      {savedNotice && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          {savedNotice}
        </div>
      )}

      {/* Global Upload Validation Controls */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <h2 className="mb-4 text-sm font-semibold text-slate-900">Upload &amp; Imputation Rules</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          <label className="space-y-1">
            <span className="font-medium text-slate-700">Schema Name</span>
            <input
              type="text"
              value={schema.schema_name}
              onChange={(e) => setSchema({ ...schema, schema_name: e.target.value })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-slate-800 focus:border-indigo-500 focus:outline-none"
            />
          </label>
          <label className="space-y-1">
            <span className="font-medium text-slate-700">Max Excel Size (MB)</span>
            <input
              type="number"
              min={1}
              max={50}
              value={schema.max_file_size_mb}
              onChange={(e) => setSchema({ ...schema, max_file_size_mb: Number(e.target.value) || 10 })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 tabular-nums text-slate-800 focus:border-indigo-500 focus:outline-none"
            />
          </label>
          <label className="space-y-1">
            <span className="font-medium text-slate-700">Max Missing Required % (Warning)</span>
            <input
              type="number"
              min={0}
              max={100}
              value={schema.max_missing_required_pct_warning}
              onChange={(e) =>
                setSchema({ ...schema, max_missing_required_pct_warning: Number(e.target.value) || 0 })
              }
              className="w-full rounded-lg border border-slate-300 px-3 py-2 tabular-nums text-slate-800 focus:border-indigo-500 focus:outline-none"
            />
          </label>
          <label className="flex items-center gap-2.5 pt-5 cursor-pointer">
            <input
              type="checkbox"
              checked={schema.allow_imputation_for_missing_features}
              onChange={(e) =>
                setSchema({ ...schema, allow_imputation_for_missing_features: e.target.checked })
              }
              className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
            />
            <span className="font-medium text-slate-700">Allow training-median imputation</span>
          </label>
        </div>
      </div>

      {/* Column Definitions Table */}
      <div className="rounded-xl border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-4">
          <h2 className="text-sm font-semibold text-slate-900">Academic Column Contract &amp; Header Aliases</h2>
          <p className="text-xs text-slate-500">
            Example: if your college grades GPA on a 0–4 scale, change <code className="font-mono">previous_gpa</code> Max to <strong>4</strong>; validation checks [0, 4] and auto-scales to the model&apos;s [0, 10] feature scale.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="px-4 py-3 font-semibold">Canonical Field</th>
                <th className="px-4 py-3 font-semibold">Display Label</th>
                <th className="px-4 py-3 font-semibold">Required</th>
                <th className="px-4 py-3 font-semibold">Raw Min</th>
                <th className="px-4 py-3 font-semibold">Raw Max</th>
                <th className="px-4 py-3 font-semibold">Model Scale</th>
                <th className="px-4 py-3 font-semibold">Header Aliases (comma-separated)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {schema.columns.map((col, idx) => {
                const isNumeric = col.role === "feature";
                const willScale =
                  isNumeric &&
                  col.min_value !== null &&
                  col.max_value !== null &&
                  col.model_min !== null &&
                  col.model_max !== null &&
                  (col.min_value !== col.model_min || col.max_value !== col.model_max);

                return (
                  <tr key={col.name} className={willScale ? "bg-indigo-50/30" : ""}>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <div className="font-mono font-medium text-slate-800">{col.name}</div>
                      <div className="text-[10px] uppercase tracking-wider text-slate-400">{col.role}</div>
                    </td>
                    <td className="px-4 py-3">
                      <input
                        type="text"
                        value={col.display_name}
                        onChange={(e) => updateCol(idx, { display_name: e.target.value })}
                        className="w-40 rounded border border-slate-300 px-2 py-1 text-xs text-slate-800"
                      />
                    </td>
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        checked={col.required}
                        disabled={col.name === "student_id"}
                        onChange={(e) => updateCol(idx, { required: e.target.checked })}
                        className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                      />
                    </td>
                    <td className="px-4 py-3">
                      {isNumeric ? (
                        <input
                          type="number"
                          step="any"
                          value={col.min_value ?? ""}
                          onChange={(e) =>
                            updateCol(idx, { min_value: e.target.value === "" ? null : Number(e.target.value) })
                          }
                          className="w-20 rounded border border-slate-300 px-2 py-1 tabular-nums text-xs text-slate-800"
                        />
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {isNumeric ? (
                        <input
                          type="number"
                          step="any"
                          value={col.max_value ?? ""}
                          onChange={(e) =>
                            updateCol(idx, { max_value: e.target.value === "" ? null : Number(e.target.value) })
                          }
                          className="w-20 rounded border border-slate-300 px-2 py-1 tabular-nums text-xs text-slate-800"
                        />
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap tabular-nums">
                      {isNumeric && col.model_min !== null && col.model_max !== null ? (
                        <div>
                          <span className="text-slate-600">
                            {col.model_min}–{col.model_max}
                          </span>
                          {willScale && (
                            <div className="text-[10px] font-semibold text-indigo-700">Auto-scaling ON</div>
                          )}
                        </div>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <input
                        type="text"
                        value={col.aliases.join(", ")}
                        onChange={(e) =>
                          updateCol(idx, {
                            aliases: e.target.value
                              .split(",")
                              .map((s) => s.trim())
                              .filter(Boolean),
                          })
                        }
                        className="w-72 max-w-full rounded border border-slate-300 px-2 py-1 text-xs text-slate-700"
                      />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

