from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import mutual_info_classif


@dataclass(frozen=True)
class FeatureWeights:
    method: str
    encoded: np.ndarray
    semantic: dict[str, float]


def blend_with_uniform(weights: np.ndarray, strength: float) -> np.ndarray:
    """在普通 MSE（0）与完整特征加权（1）之间线性插值。"""
    if not 0 <= strength <= 1:
        raise ValueError("strength must be between 0 and 1")
    values = np.asarray(weights, dtype=np.float64)
    if values.ndim != 1 or len(values) == 0:
        raise ValueError("weights must be a non-empty one-dimensional array")
    if not np.isfinite(values).all() or np.any(values <= 0):
        raise ValueError("weights must be finite and positive")
    normalized = values / values.mean()
    blended = 1.0 + strength * (normalized - 1.0)
    return blended.astype(np.float32)


def _semantic_weights(
    encoded_importance: np.ndarray,
    groups: dict[str, list[int]],
    *,
    floor: float = 0.05,
) -> tuple[np.ndarray, dict[str, float]]:
    """聚合 One-Hot 重要性，再按组大小分配，避免高基数特征获益。"""
    semantic = {
        name: float(np.sum(encoded_importance[indices]))
        for name, indices in groups.items()
        if indices
    }
    values = np.asarray(list(semantic.values()), dtype=np.float64)
    if len(values) == 0 or not np.isfinite(values).all() or values.sum() <= 0:
        raise ValueError("无法得到有效的语义特征重要性")
    scale = float(values.mean())
    semantic = {name: max(value / scale, floor) for name, value in semantic.items()}

    encoded = np.full(len(encoded_importance), floor, dtype=np.float64)
    for name, indices in groups.items():
        if indices:
            encoded[indices] = semantic[name] / len(indices)
    encoded = np.maximum(encoded, floor)
    encoded /= encoded.mean()
    return encoded.astype(np.float32), semantic


def estimate_feature_weights(
    features: np.ndarray,
    labels: np.ndarray,
    groups: dict[str, list[int]],
    method: str,
    seed: int,
) -> FeatureWeights:
    if method == "random_forest":
        estimator = RandomForestClassifier(
            n_estimators=300,
            class_weight="balanced_subsample",
            random_state=seed,
            n_jobs=-1,
            min_samples_leaf=2,
        )
        estimator.fit(features, labels)
        importance = estimator.feature_importances_
    elif method == "mutual_information":
        importance = mutual_info_classif(features, labels, random_state=seed)
    else:
        raise ValueError(f"不支持的特征权重方法：{method}")
    encoded, semantic = _semantic_weights(np.asarray(importance), groups)
    return FeatureWeights(method=method, encoded=encoded, semantic=semantic)


def load_feature_groups(processed_dir: Path) -> dict[str, list[int]]:
    metadata = json.loads((processed_dir / "metadata.json").read_text(encoding="utf-8"))
    return {
        str(name): [int(index) for index in indices]
        for name, indices in metadata["encoded_feature_groups"].items()
    }


def select_top_feature_indices(
    semantic_weights: dict[str, float],
    groups: dict[str, list[int]],
    top_k: int,
) -> np.ndarray:
    """选择前 k 个原始语义特征对应的全部编码维度。"""
    if not 0 < top_k <= len(semantic_weights):
        raise ValueError("top_k must be positive and no larger than the feature count")
    selected_names = sorted(
        semantic_weights, key=semantic_weights.__getitem__, reverse=True
    )[:top_k]
    indices = sorted(index for name in selected_names for index in groups[name])
    if not indices:
        raise ValueError("selected semantic features contain no encoded dimensions")
    return np.asarray(indices, dtype=np.int64)
