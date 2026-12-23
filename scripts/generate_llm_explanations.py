"""Generate validated natural-language faculty & student explanations from saved SHAP outputs.

Supports Groq and OpenRouter sequentially via `--provider` or `LLM_PROVIDER`, plus optional
`--compare-providers` mode. Reads `reports/oulad_explainability/individual_explanations.json`
strictly read-only and never retrains models or modifies SHAP files.
"""

from __future__ import annotations

import argparse
import copy
import json
import logging
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.explainability.llm import (  # noqa: E402
    ExplanationGenerator,
    GroqExplanationClient,
    GroqExplanationConfig,
    OpenRouterExplanationConfig,
    SUPPORTED_PROVIDERS,
    create_llm_provider,
    load_provider_config,
)

DEFAULT_INPUT = PROJECT_ROOT / "reports" / "oulad_explainability" / "individual_explanations.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "reports" / "oulad_llm_explanations"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate Groq/OpenRouter/fallback NL explanations from saved SHAP records."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Path to individual_explanations.json.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Output directory for reports.")
    parser.add_argument(
        "--provider",
        choices=list(SUPPORTED_PROVIDERS),
        default=None,
        help="Override LLM_PROVIDER for this run only (groq | openrouter).",
    )
    parser.add_argument(
        "--compare-providers",
        nargs=2,
        metavar=("PROVIDER_A", "PROVIDER_B"),
        default=None,
        help="Run the exact same anonymized records sequentially across two providers and write a comparison report.",
    )
    parser.add_argument(
        "--records",
        nargs="+",
        default=[
            "binary_primary_xgboost:ENROLL-D60-001",
            "binary_primary_xgboost:ENROLL-D60-004",
            "multiclass_primary_random_forest_balanced:ENROLL-D90-002",
        ],
        help="Exact '<section>:<enrollment_ref>' selectors to process (must be <= 3 for --verify-live / --compare-providers).",
    )
    parser.add_argument(
        "--verify-live",
        action="store_true",
        help="Controlled live verification: requires API key & model, checks availability, runs 3 records (6 sequential calls).",
    )
    parser.add_argument(
        "--no-fallback",
        action="store_true",
        help="Fail instead of using deterministic fallback when provider is unavailable or validation fails.",
    )
    return parser.parse_args(argv)


def _select_records(data: dict[str, Any], selectors: list[str]) -> list[tuple[str, dict[str, Any]]]:
    selected: list[tuple[str, dict[str, Any]]] = []
    for sel in selectors:
        if ":" not in sel:
            raise SystemExit(f"Invalid record selector {sel!r}; expected '<section>:<enrollment_ref>'.")
        section_key, ref = sel.split(":", 1)
        matches = [r for r in data.get(section_key, []) if r.get("enrollment_ref") == ref]
        if not matches:
            raise SystemExit(f"Selector {sel!r} not found in input artifact.")
        selected.append((section_key, matches[0]))
    return selected


def _verify_numerical_preservation(before: dict[str, Any], pair_dict: dict[str, Any]) -> dict[str, bool]:
    after = pair_dict["original_shap_record"]
    checks = {
        "original_record_identical": before == after,
        "predicted_outcome_preserved_faculty": pair_dict["faculty"]["explanation"]["predicted_outcome"]
        == before["predicted_outcome"],
        "predicted_outcome_preserved_student": pair_dict["student"]["explanation"]["predicted_outcome"]
        == before["predicted_outcome"],
        "output_space_preserved": pair_dict["output_space"] == before["output_space"],
    }
    if before["task"] == "binary":
        checks["binary_probability_preserved"] = (
            pair_dict["faculty"]["original_shap_payload"]["predicted_at_risk_probability"]
            == before["predicted_at_risk_probability"]
        )
    else:
        checks["multiclass_probabilities_preserved"] = (
            pair_dict["faculty"]["original_shap_payload"]["predicted_probabilities"]
            == before["predicted_probabilities"]
        )
    return checks


def _build_provider_for_cli(
    provider_name: str,
    cfg: GroqExplanationConfig | OpenRouterExplanationConfig,
) -> Any:
    # Keep GroqExplanationClient hookable for backward compatibility with existing tests.
    if provider_name == "groq" and isinstance(cfg, GroqExplanationConfig):
        from src.explainability.llm.providers import GroqProvider

        return GroqProvider(cfg, client=GroqExplanationClient(cfg))
    return create_llm_provider(cfg)


def _run_single_provider(
    *,
    provider_name: str,
    cfg: GroqExplanationConfig | OpenRouterExplanationConfig,
    selected: list[tuple[str, dict[str, Any]]],
    input_path: Path,
    output_dir: Path,
    verify_live: bool,
    output_filename: str,
    log: logging.Logger,
) -> tuple[int, dict[str, Any]]:
    provider = _build_provider_for_cli(provider_name, cfg)
    available_models_check: dict[str, Any] = {"checked": False}

    if verify_live:
        if isinstance(cfg, OpenRouterExplanationConfig) and not (cfg.model and cfg.model.strip()):
            log.error("OPENROUTER_MODEL is not configured. Select an active model from OpenRouter before live verification.")
            return 2, {"provider": provider_name, "status": "MISSING_MODEL"}
        if not cfg.is_configured:
            key_var = "OPENROUTER_API_KEY" if provider_name == "openrouter" else "GROQ_API_KEY"
            log.error("%s is not configured. Live %s verification requires %s.", key_var, provider_name, key_var)
            return 2, {"provider": provider_name, "status": "MISSING_API_KEY"}
        available = provider.list_available_models()
        model_ok = provider.requested_model in available
        available_models_check = {
            "checked": True,
            "configured_model": provider.requested_model,
            "model_available": model_ok,
            "available_models_count": len(available),
        }
        if not model_ok:
            preview = ", ".join(available[:20])
            log.error(
                "Configured model %r is not listed by %s (/models). Available (%d): %s%s",
                provider.requested_model,
                provider_name,
                len(available),
                preview,
                "..." if len(available) > 20 else "",
            )
            return 3, {"provider": provider_name, "status": "MODEL_UNAVAILABLE", "model_availability": available_models_check}

    generator = ExplanationGenerator(config=cfg, provider=provider)
    results = []
    summary_rows = []
    call_seq = 0
    # Strictly sequential execution: one enrollment & audience call completes before the next begins.
    for section_key, rec in selected:
        before = copy.deepcopy(rec)
        pair = generator.generate_pair(rec)
        pair_dict = pair.model_dump(mode="json")
        preservation = _verify_numerical_preservation(before, pair_dict)
        results.append(
            {
                "source_section": section_key,
                "numerical_preservation": preservation,
                "result": pair_dict,
            }
        )
        for aud in ("faculty", "student"):
            call_seq += 1
            m = pair_dict[aud]["metadata"]
            v = pair_dict[aud]["validation"]
            rl_events = m.get("rate_limit_events") or []
            live_ok = (m["source"] in {"groq_api", "openrouter_api"}) and (not m["used_fallback"]) and bool(v["is_valid"])
            privacy_ok = len(v.get("pii_violations") or []) == 0 and len(v.get("demographic_violations") or []) == 0
            tok = m.get("token_usage") or {}
            row = {
                "call_sequence_index": call_seq,
                "provider": m.get("provider", provider_name),
                "section": section_key,
                "enrollment_ref": pair_dict["enrollment_ref"],
                "audience": aud,
                "requested_model": m.get("requested_model") or provider.requested_model,
                "model": m["model"],
                "source": m["source"],
                "live_api_success": live_ok,
                "groq_api_success": live_ok and provider_name == "groq",
                "used_fallback": m["used_fallback"],
                "fallback_reason": m["fallback_reason"],
                "attempts": m["attempts"],
                "latency_ms": m["latency_ms"],
                "input_tokens": tok.get("prompt_tokens"),
                "output_tokens": tok.get("completion_tokens"),
                "token_usage": m["token_usage"],
                "json_mode_used": m.get("json_mode_used"),
                "rate_limit_429_count": len(rl_events),
                "rate_limit_causes": [e.get("limit_cause") for e in rl_events],
                "rate_limit_events": rl_events,
                "validation_is_valid": v["is_valid"],
                "validation_issues_count": len(v["issues"]),
                "untraced_evidence_warnings": len(v.get("untraced_evidence_items") or []),
                "rejected_llm_validation": pair_dict[aud].get("rejected_llm_validation") is not None,
                "calibration_warning_present": v["calibration_warning_present"],
                "student_privacy_ok": privacy_ok,
                "all_numerical_preserved": all(preservation.values()),
            }
            summary_rows.append(row)

    total_calls = len(summary_rows)
    live_success_count = sum(1 for r in summary_rows if r["live_api_success"])
    fallback_count = sum(1 for r in summary_rows if r["used_fallback"])
    rate_limit_fallback_count = sum(
        1 for r in summary_rows if r["used_fallback"] and r["rate_limit_429_count"] > 0
    )
    validation_fallback_count = sum(
        1
        for r in summary_rows
        if r["used_fallback"] and str(r["fallback_reason"] or "").startswith("llm_validation_failed:")
    )
    api_error_fallback_count = fallback_count - validation_fallback_count
    all_live_ok = (live_success_count == total_calls and fallback_count == 0)
    verification_counts = {
        "provider": provider_name,
        "requested_model": provider.requested_model,
        "returned_models": sorted({r["model"] for r in summary_rows if r["model"]}),
        "total_calls": total_calls,
        "successful_live_api_calls": live_success_count,
        "groq_api_success_count": live_success_count if provider_name == "groq" else 0,
        "fallback_count": fallback_count,
        "rate_limit_fallback_count": rate_limit_fallback_count,
        "api_error_fallback_count": api_error_fallback_count,
        "validation_fallback_count": validation_fallback_count,
        "total_429_events": sum(r["rate_limit_429_count"] for r in summary_rows),
        "all_calibration_warnings_present": all(r["calibration_warning_present"] for r in summary_rows),
        "all_numerical_preserved": all(r["all_numerical_preserved"] for r in summary_rows),
        "all_student_privacy_ok": all(r["student_privacy_ok"] for r in summary_rows),
        "all_groq_live_succeeded": all_live_ok if provider_name == "groq" else False,
        "all_live_succeeded": all_live_ok,
        "final_verification_status": "PASS" if all_live_ok else "INCOMPLETE",
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    out_file = output_dir / output_filename
    out_payload = {
        "mode": "live_verification" if verify_live else "sample_generation",
        "provider": provider_name,
        "execution_mode": "sequential",
        "config_summary": cfg.safe_summary(),
        "model_availability": available_models_check,
        "input_artifact": str(input_path),
        "count": len(results),
        "verification_counts": verification_counts,
        "summary": summary_rows,
        "explanations": results,
    }
    out_file.write_text(json.dumps(out_payload, indent=2), encoding="utf-8")
    log.info(
        "Wrote %d explanation pair(s) for provider=%s to %s | live_api_success=%d/%d | fallback=%d",
        len(results),
        provider_name,
        out_file,
        live_success_count,
        total_calls,
        fallback_count,
    )
    if verify_live and not all_live_ok:
        log.error(
            "Live verification INCOMPLETE for %s: %d/%d calls succeeded directly; %d used fallback (fallbacks are NOT counted as provider successes).",
            provider_name,
            live_success_count,
            total_calls,
            fallback_count,
        )
        return 4, out_payload
    return 0, out_payload


def _build_comparison_entry(report: dict[str, Any]) -> dict[str, Any]:
    rows = report.get("summary", [])
    counts = report.get("verification_counts", {})
    total = counts.get("total_calls", len(rows)) or 1
    latencies = [r["latency_ms"] for r in rows if isinstance(r.get("latency_ms"), (int, float))]
    in_tokens = [r["input_tokens"] for r in rows if isinstance(r.get("input_tokens"), int)]
    out_tokens = [r["output_tokens"] for r in rows if isinstance(r.get("output_tokens"), int)]
    return {
        "provider": report.get("provider"),
        "requested_model": counts.get("requested_model"),
        "returned_models": counts.get("returned_models"),
        "total_calls": counts.get("total_calls", len(rows)),
        "successful_live_api_calls": counts.get("successful_live_api_calls", 0),
        "json_schema_valid_calls": sum(1 for r in rows if r.get("validation_is_valid")),
        "validation_rejection_count": counts.get("validation_fallback_count", 0),
        "validation_rejection_rate": round(counts.get("validation_fallback_count", 0) / total, 4),
        "api_error_fallback_count": counts.get("api_error_fallback_count", 0),
        "rate_limit_fallback_count": counts.get("rate_limit_fallback_count", 0),
        "total_429_events": counts.get("total_429_events", 0),
        "fallback_count": counts.get("fallback_count", 0),
        "untraced_evidence_warnings_total": sum(r.get("untraced_evidence_warnings", 0) for r in rows),
        "all_numerical_preserved": counts.get("all_numerical_preserved", False),
        "all_student_privacy_ok": counts.get("all_student_privacy_ok", False),
        "all_calibration_warnings_present": counts.get("all_calibration_warnings_present", False),
        "mean_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
        "total_input_tokens": sum(in_tokens) if in_tokens else 0,
        "total_output_tokens": sum(out_tokens) if out_tokens else 0,
        "prompt_hashes_sha256": {
            f"{e['result']['enrollment_ref']}:{aud}": e["result"][aud]["metadata"]["user_prompt_sha256"]
            for e in report.get("explanations", [])
            for aud in ("faculty", "student")
        },
        "final_verification_status": counts.get("final_verification_status", "INCOMPLETE"),
    }


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    log = logging.getLogger(__name__)
    args = parse_args(argv)

    if (args.verify_live or args.compare_providers) and len(args.records) > 3:
        raise SystemExit(f"Live verification and comparison cap execution at 3 records; got {len(args.records)}.")

    data = json.loads(args.input.read_text(encoding="utf-8"))
    selected = _select_records(data, args.records)

    if args.compare_providers:
        provs = [p.strip().lower() for p in args.compare_providers]
        for p in provs:
            if p not in SUPPORTED_PROVIDERS:
                raise SystemExit(f"Unsupported provider in --compare-providers: {p!r}. Supported: {SUPPORTED_PROVIDERS}")

        comparison_results: list[dict[str, Any]] = []
        exit_code = 0
        for p in provs:
            cfg = load_provider_config(p)
            if args.no_fallback:
                cfg = replace(cfg, allow_fallback=False)
            out_name = f"comparison_{p}_report.json"
            rc, report = _run_single_provider(
                provider_name=p,
                cfg=cfg,
                selected=selected,
                input_path=args.input,
                output_dir=args.output_dir,
                verify_live=args.verify_live,
                output_filename=out_name,
                log=log,
            )
            if rc != 0:
                exit_code = rc
            if "summary" in report:
                entry = _build_comparison_entry(report)
                entry["report_file"] = str(args.output_dir / out_name)
                comparison_results.append(entry)
            else:
                comparison_results.append({"provider": p, "status": report.get("status", "FAILED")})

        # Confirm identical prompts across compared providers when both ran.
        prompts_identical: bool | None = None
        if len(comparison_results) == 2 and all("prompt_hashes_sha256" in c for c in comparison_results):
            prompts_identical = comparison_results[0]["prompt_hashes_sha256"] == comparison_results[1]["prompt_hashes_sha256"]
        for c in comparison_results:
            c.pop("prompt_hashes_sha256", None)

        args.output_dir.mkdir(parents=True, exist_ok=True)
        comp_file = args.output_dir / "provider_comparison_report.json"
        comp_payload = {
            "mode": "provider_comparison",
            "execution_mode": "sequential",
            "records": args.records,
            "identical_prompts_verified": prompts_identical,
            "providers": comparison_results,
            "note": "Deterministic metric comparison only; API availability failures are reported separately from output validation failures. No fluency ranking is claimed.",
        }
        comp_file.write_text(json.dumps(comp_payload, indent=2), encoding="utf-8")
        log.info("Wrote provider comparison report to %s", comp_file)
        return exit_code

    cfg = load_provider_config(args.provider)
    provider_name = "openrouter" if isinstance(cfg, OpenRouterExplanationConfig) else "groq"
    if args.no_fallback:
        cfg = replace(cfg, allow_fallback=False)

    # Preserve existing Groq live_verification_report.json when running OpenRouter separately.
    if args.verify_live:
        out_name = "live_verification_report.json" if provider_name == "groq" else f"live_verification_report_{provider_name}.json"
    else:
        out_name = "sample_llm_explanations.json" if provider_name == "groq" else f"sample_llm_explanations_{provider_name}.json"

    rc, _ = _run_single_provider(
        provider_name=provider_name,
        cfg=cfg,
        selected=selected,
        input_path=args.input,
        output_dir=args.output_dir,
        verify_live=args.verify_live,
        output_filename=out_name,
        log=log,
    )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
