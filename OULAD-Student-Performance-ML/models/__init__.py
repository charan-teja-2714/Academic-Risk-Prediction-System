"""Model configurations and training entrypoints for OULAD binary & multiclass tasks."""

from .model_config import (
    DEFAULT_BINARY_XGBOOST_PARAMS,
    DEFAULT_MULTICLASS_RF_PARAMS,
    ModelConfig,
    build_binary_pipeline,
    build_multiclass_pipeline,
    build_preprocessor,
)
from .train_binary import train_binary_model
from .train_multiclass import train_multiclass_model

__all__ = [
    "DEFAULT_BINARY_XGBOOST_PARAMS",
    "DEFAULT_MULTICLASS_RF_PARAMS",
    "ModelConfig",
    "build_binary_pipeline",
    "build_multiclass_pipeline",
    "build_preprocessor",
    "train_binary_model",
    "train_multiclass_model",
]

