import numpy as np
import pandas as pd
import shap

from .pricing_pipeline import STRUCTURAL_FEATURES


def explain_prediction(
    model,
    row: pd.DataFrame,
    feature_baseline: pd.Series | None = None,
    feature_names: list[str] | None = None,
) -> dict[str, float]:
    """SHAP values for tree models, deterministic marginal effects otherwise.

    ``feature_names`` comes from the fitted model so contributions line up with
    the columns the model was actually trained on, including location features
    when they are present.
    """
    names = feature_names or list(STRUCTURAL_FEATURES)
    features = row[names]
    try:
        shap_values = shap.TreeExplainer(model).shap_values(features)
        return dict(zip(names, np.asarray(shap_values)[0].tolist()))
    except Exception:
        if feature_baseline is None:
            raise
        prediction = float(model.predict(features)[0])
        contributions: dict[str, float] = {}
        for column in names:
            counterfactual = features.copy()
            counterfactual.loc[:, column] = feature_baseline[column]
            contributions[column] = prediction - float(model.predict(counterfactual)[0])
        return contributions
