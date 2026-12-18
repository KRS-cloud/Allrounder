"""Loads the trained EduPredict models (see ml/edupredict/train.py and MODEL_CARD.md)."""
import json
import logging
import os

log = logging.getLogger(__name__)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
MODEL_DIR = os.path.join(ROOT, "ml", "edupredict", "models")


class Predictor:
    def __init__(self, model_dir=MODEL_DIR):
        import joblib
        import pandas as pd

        self._pd = pd
        self.risk_model = joblib.load(os.path.join(model_dir, "risk_classifier.joblib"))
        self.grade_model = joblib.load(os.path.join(model_dir, "grade_regressor.joblib"))
        with open(os.path.join(model_dir, "metrics.json")) as fh:
            self.metrics = json.load(fh)

    def predict(self, internal_pct, past_failures):
        X = self._pd.DataFrame([{"internal_pct": float(internal_pct), "past_failures": min(int(past_failures), 3)}])
        risk = float(self.risk_model.predict_proba(X)[0, 1])
        expected = float(min(100.0, max(0.0, self.grade_model.predict(X)[0])))
        mae = self.metrics["regression"]["test"]["mae"]
        return {"at_risk": risk >= 0.5, "risk_probability": round(risk, 3),
                "expected_pct": round(expected, 1), "error_margin": round(mae, 1),
                "inputs": {"internal_pct": round(float(internal_pct), 1), "past_failures": int(past_failures)}}


_cached = None


def get_predictor():
    """Return the predictor, or None if the model files are missing or cannot be loaded
    (for example after a scikit-learn upgrade: run `python -m ml.edupredict.train`)."""
    global _cached
    if _cached is None:
        try:
            _cached = Predictor()
        except Exception as exc:
            log.warning("EduPredict models unavailable: %s", exc)
            return None
    return _cached


def load_metrics():
    try:
        with open(os.path.join(MODEL_DIR, "metrics.json")) as fh:
            return json.load(fh)
    except OSError:
        return None
