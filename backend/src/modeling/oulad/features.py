"""Leak-free scikit-learn preprocessing transformers fitted strictly inside training folds."""

from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .config import CLICK_FEATURE_PREFIXES, ClickTransformMode


class TrainFoldPercentileClipper(BaseEstimator, TransformerMixin):
    """Clip non-negative click features at upper percentile learned strictly on X_train."""

    def __init__(self, upper_percentile: float = 99.0) -> None:
        self.upper_percentile = upper_percentile

    def fit(self, X, y=None):
        arr = np.asarray(X, dtype=float)
        # Compute upper fence per column strictly from training data
        self.upper_bounds_ = np.nanpercentile(arr, self.upper_percentile, axis=0)
        self.upper_bounds_ = np.where(np.isfinite(self.upper_bounds_), self.upper_bounds_, np.inf)
        return self

    def transform(self, X):
        arr = np.asarray(X, dtype=float)
        return np.clip(arr, a_min=0.0, a_max=self.upper_bounds_)


class NonNegativeLog1p(BaseEstimator, TransformerMixin):
    """Apply stateless log1p(max(0, x)) to skewed non-negative click counts."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        arr = np.asarray(X, dtype=float)
        return np.log1p(np.maximum(arr, 0.0))


def split_click_vs_other_numeric(numeric_cols: list[str]) -> tuple[list[str], list[str]]:
    click_cols = [
        c for c in numeric_cols if any(c == p or c.startswith(p) for p in CLICK_FEATURE_PREFIXES)
    ]
    other_cols = [c for c in numeric_cols if c not in set(click_cols)]
    return click_cols, other_cols


def build_preprocessor(
    numeric_cols: list[str],
    categorical_cols: list[str],
    scale_numeric: bool,
    click_transform: ClickTransformMode = "none",
) -> ColumnTransformer:
    """Build a leakage-safe ColumnTransformer fitted strictly on training folds.

    - Numerical: median imputation (+ optional click transform) (+ optional StandardScaler)
    - Categorical: most_frequent imputation + OneHotEncoder(handle_unknown='ignore', sparse_output=False)
    """
    click_cols, other_num_cols = split_click_vs_other_numeric(numeric_cols)
    transformers = []

    if click_transform == "none" or not click_cols:
        num_steps = [("imputer", SimpleImputer(strategy="median"))]
        if scale_numeric:
            num_steps.append(("scaler", StandardScaler()))
        transformers.append(("num", Pipeline(num_steps), numeric_cols))
    else:
        click_steps = [("imputer", SimpleImputer(strategy="median"))]
        if click_transform == "log1p":
            click_steps.append(("log1p", NonNegativeLog1p()))
        elif click_transform == "clip_p99":
            click_steps.append(("clip_p99", TrainFoldPercentileClipper(upper_percentile=99.0)))
        else:
            raise ValueError(f"Unsupported click_transform: {click_transform}")
        if scale_numeric:
            click_steps.append(("scaler", StandardScaler()))
        transformers.append(("num_clicks", Pipeline(click_steps), click_cols))

        if other_num_cols:
            other_steps = [("imputer", SimpleImputer(strategy="median"))]
            if scale_numeric:
                other_steps.append(("scaler", StandardScaler()))
            transformers.append(("num_other", Pipeline(other_steps), other_num_cols))

    cat_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    transformers.append(("cat", cat_pipeline, categorical_cols))

    return ColumnTransformer(transformers=transformers, remainder="drop")

