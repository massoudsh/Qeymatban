import pandas as pd
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

from .pricing_pipeline import STRUCTURAL_FEATURES

# Features reported in the adjustment grid. Location columns are included only
# when the model uses them, because a delta for a column the model ignores would
# be zero and just add noise to the table.
ADJUSTABLE_FEATURES = STRUCTURAL_FEATURES


class ComparablesFinder:
    """Nearest-neighbour comparable lookup over standardized structural features.

    Similarity is computed on the same encoded matrix the price model sees, so a
    "comparable" is comparable in the terms the model actually uses.
    """

    def __init__(self, n_neighbors: int = 5) -> None:
        self.n_neighbors = n_neighbors
        self.scaler = StandardScaler()
        self.nn = NearestNeighbors(metric="cosine")
        self._ids: list[str] = []
        self._rows: pd.DataFrame | None = None
        self._fitted_neighbors = 0
        self.feature_names: list[str] = list(STRUCTURAL_FEATURES)

    def fit(self, df: pd.DataFrame, feature_names: list[str] | None = None, id_col: str = "id") -> None:
        self.feature_names = feature_names or list(STRUCTURAL_FEATURES)
        matrix = df[self.feature_names].fillna(0)
        self.scaler.fit(matrix)
        self._fitted_neighbors = min(self.n_neighbors, len(df))
        self.nn.fit(self.scaler.transform(matrix))
        self._ids = df[id_col].astype(str).tolist()
        # Keep the original rows so the caller can price each comparable.
        self._rows = df.reset_index(drop=True)

    def candidates(self, target: pd.DataFrame, k: int | None = None) -> list[dict]:
        """Neighbours with their own attributes and sale details."""
        if self._rows is None or self._fitted_neighbors == 0:
            return []
        k = min(k or self._fitted_neighbors, self._fitted_neighbors)
        matrix = target[self.feature_names].fillna(0)
        distances, indices = self.nn.kneighbors(self.scaler.transform(matrix), n_neighbors=k)

        results: list[dict] = []
        for position, (index, distance) in enumerate(zip(indices[0], distances[0]), start=1):
            row = self._rows.iloc[int(index)]
            results.append(
                {
                    "id": self._ids[int(index)],
                    "similarity": float(max(0.0, 1 - distance)),
                    "rank": position,
                    "row": row,
                    "sold_price": float(row["sold_price"]) if "sold_price" in row else None,
                    "sold_date": str(row["sold_date"])[:10] if "sold_date" in row else None,
                    "neighborhood": str(row["neighborhood"]) if "neighborhood" in row else None,
                }
            )
        return results

    def find(self, target: pd.DataFrame) -> list[list[dict]]:
        """Backwards-compatible shape: one list of ``{id, similarity}`` per row."""
        return [
            [{"id": item["id"], "similarity": item["similarity"]} for item in self.candidates(target.iloc[[index]])]
            for index in range(len(target))
        ]


def build_adjustment_grid(
    predict,
    subject: pd.Series,
    comparable: pd.Series,
    feature_names: list[str],
    features: tuple[str, ...] = ADJUSTABLE_FEATURES,
) -> tuple[list[dict], float]:
    """Itemized deltas that turn a comparable into the subject property.

    Each delta is the model's own answer to "what if this attribute matched the
    subject?", which is the same question an appraiser answers by hand. The
    returned total is the sum of those deltas.
    """
    base_frame = comparable[feature_names].to_frame().T.astype(float)
    baseline = float(predict(base_frame)[0])
    adjustments: list[dict] = []

    for feature in features:
        if feature not in feature_names or feature not in subject or feature not in comparable:
            continue
        if subject[feature] == comparable[feature]:
            continue
        counterfactual = base_frame.copy()
        counterfactual[feature] = subject[feature]
        delta = float(predict(counterfactual)[0]) - baseline
        adjustments.append(
            {
                "feature": feature,
                "from": _plain(comparable[feature]),
                "to": _plain(subject[feature]),
                "delta": delta,
            }
        )

    return adjustments, sum(item["delta"] for item in adjustments)


def _plain(value):
    if isinstance(value, bool) or type(value).__name__ == "bool_":
        return bool(value)
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return value
    return int(numeric) if numeric.is_integer() else numeric
