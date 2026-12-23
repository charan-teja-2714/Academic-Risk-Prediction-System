"""Reproducible, leakage-safe OULAD preprocessing package."""

from .config import OuladPipelineConfig
from .pipeline import run_oulad_pipeline

__all__ = ["OuladPipelineConfig", "run_oulad_pipeline"]

