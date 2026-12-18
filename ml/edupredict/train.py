"""EduPredict – train and evaluate the academic performance models.

Run from the project root:
    python -m ml.edupredict.train

What it does (every number in the report comes from this script, nothing is typed by hand):
1. Load the real UCI Student Performance dataset (649 students).
2. Clean it and create the features the web app can actually collect from a B.Tech student:
     internal_pct    = average of the two period grades (G1, G2) as a percentage
     past_failures   = number of past failed courses (0-3)
3. Two prediction problems:
     a) classification: is the student AT RISK (final grade below 50%)?
     b) regression:     what final percentage is expected?
4. Split 60% train / 20% validation / 20% test (stratified by risk), with a fixed seed.
   All preprocessing is inside sklearn Pipelines and is fitted on training data only (no leakage).
5. Compare several algorithms + a "dumb" baseline on the validation set, pick the best,
   retrain it on train+validation, and report the TEST score once.
6. Save the two chosen models, metrics.json, a model card and EDA charts.
"""
import json
import os
from datetime import date

import joblib
import matplotlib
import numpy as np
import pandas as pd
import sklearn
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import (GradientBoostingClassifier, GradientBoostingRegressor,
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score, mean_absolute_error,
                             mean_squared_error, precision_score, r2_score, recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(HERE, "data", "student-por.csv")
MODELS = os.path.join(HERE, "models")
CHARTS = os.path.join(ROOT, "app", "static", "ml")
SEED = 42
FEATURES = ["internal_pct", "past_failures"]
RISK_THRESHOLD_PCT = 50.0  # dataset pass mark: 10 out of 20


def load():
    df = pd.read_csv(DATA, sep=";")
    for col in ("G1", "G2", "G3"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    before = len(df)
    df = df.dropna(subset=["G1", "G2", "G3", "failures"]).copy()
    df["internal_pct"] = (df["G1"] + df["G2"]) / 2 / 20 * 100
    df["past_failures"] = df["failures"].clip(0, 3)
    df["final_pct"] = df["G3"] / 20 * 100
    df["at_risk"] = (df["final_pct"] < RISK_THRESHOLD_PCT).astype(int)
    return df, before - len(df)


def eda(df):
    os.makedirs(CHARTS, exist_ok=True)
    colors = ["#4f46e5", "#7c3aed", "#06b6d4"]
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.hist(df["final_pct"], bins=20, color=colors[0], edgecolor="white")
    ax.axvline(RISK_THRESHOLD_PCT, color="#ef4444", linestyle="--", label="50% risk line")
    ax.set(title="Distribution of final grades", xlabel="Final grade (%)", ylabel="Students")
    ax.legend(); fig.tight_layout(); fig.savefig(os.path.join(CHARTS, "eda_final_grades.png"), dpi=110); plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.scatter(df["internal_pct"], df["final_pct"], s=12, alpha=.5, color=colors[1])
    ax.set(title="Internal (period) marks vs final grade", xlabel="Internal marks (%)", ylabel="Final grade (%)")
    fig.tight_layout(); fig.savefig(os.path.join(CHARTS, "eda_internal_vs_final.png"), dpi=110); plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 3.6))
    rate = df.groupby("past_failures")["at_risk"].mean() * 100
    ax.bar(rate.index.astype(str), rate.values, color=colors[2])
    ax.set(title="Share of at-risk students by past failures", xlabel="Past failures", ylabel="At risk (%)")
    fig.tight_layout(); fig.savefig(os.path.join(CHARTS, "eda_failures_risk.png"), dpi=110); plt.close(fig)

    corr = df[["internal_pct", "past_failures", "absences", "studytime", "final_pct"]].corr()["final_pct"]
    return {
        "rows": int(len(df)),
        "at_risk_count": int(df["at_risk"].sum()),
        "at_risk_share": round(float(df["at_risk"].mean()), 4),
        "final_pct_mean": round(float(df["final_pct"].mean()), 2),
        "final_pct_std": round(float(df["final_pct"].std()), 2),
        "zero_final_grade_rows": int((df["G3"] == 0).sum()),
        "missing_values_total": int(df.isna().sum().sum()),
        "correlation_with_final_pct": {k: round(float(v), 3) for k, v in corr.items() if k != "final_pct"},
    }


def clf_metrics(model, X, y):
    pred = model.predict(X)
    proba = model.predict_proba(X)[:, 1] if hasattr(model, "predict_proba") else None
    out = {"accuracy": accuracy_score(y, pred), "precision": precision_score(y, pred, zero_division=0),
           "recall": recall_score(y, pred, zero_division=0), "f1": f1_score(y, pred, zero_division=0)}
    if proba is not None and len(set(y)) > 1:
        out["roc_auc"] = roc_auc_score(y, proba)
    return {k: round(float(v), 4) for k, v in out.items()}


def reg_metrics(model, X, y):
    pred = model.predict(X)
    return {"mae": round(float(mean_absolute_error(y, pred)), 3),
            "rmse": round(float(np.sqrt(mean_squared_error(y, pred))), 3),
            "r2": round(float(r2_score(y, pred)), 4)}


def main():
    df, dropped = load()
    eda_stats = eda(df)
    X, y_cls, y_reg = df[FEATURES], df["at_risk"], df["final_pct"]

    # 60 / 20 / 20 split, stratified on risk so every part has at-risk students.
    X_tmp, X_test, yc_tmp, yc_test, yr_tmp, yr_test = train_test_split(
        X, y_cls, y_reg, test_size=0.2, stratify=y_cls, random_state=SEED)
    X_train, X_val, yc_train, yc_val, yr_train, yr_val = train_test_split(
        X_tmp, yc_tmp, yr_tmp, test_size=0.25, stratify=yc_tmp, random_state=SEED)

    classifiers = {
        "Baseline (always 'not at risk')": DummyClassifier(strategy="most_frequent"),
        "Logistic Regression": make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000)),
        "Decision Tree": DecisionTreeClassifier(max_depth=3, class_weight="balanced", random_state=SEED),
        "Random Forest": RandomForestClassifier(n_estimators=300, max_depth=4, class_weight="balanced", random_state=SEED),
        "Gradient Boosting": GradientBoostingClassifier(n_estimators=150, max_depth=2, random_state=SEED),
    }
    regressors = {
        "Baseline (predict the average)": DummyRegressor(strategy="mean"),
        "Linear Regression": make_pipeline(StandardScaler(), LinearRegression()),
        "Decision Tree": DecisionTreeRegressor(max_depth=4, random_state=SEED),
        "Random Forest": RandomForestRegressor(n_estimators=300, max_depth=5, random_state=SEED),
        "Gradient Boosting": GradientBoostingRegressor(n_estimators=150, max_depth=2, random_state=SEED),
    }

    cls_val = {n: clf_metrics(m.fit(X_train, yc_train), X_val, yc_val) for n, m in classifiers.items()}
    reg_val = {n: reg_metrics(m.fit(X_train, yr_train), X_val, yr_val) for n, m in regressors.items()}

    # Pick by validation score (F1 for risk: we care about finding at-risk students; MAE for grades).
    best_cls = max((n for n in cls_val if not n.startswith("Baseline")), key=lambda n: cls_val[n]["f1"])
    best_reg = min((n for n in reg_val if not n.startswith("Baseline")), key=lambda n: reg_val[n]["mae"])

    X_trval = pd.concat([X_train, X_val]); yc_trval = pd.concat([yc_train, yc_val]); yr_trval = pd.concat([yr_train, yr_val])
    cls_model = classifiers[best_cls].fit(X_trval, yc_trval)
    reg_model = regressors[best_reg].fit(X_trval, yr_trval)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    cls_cv = cross_val_score(classifiers[best_cls], X_trval, yc_trval, cv=cv, scoring="f1")

    cls_test = clf_metrics(cls_model, X_test, yc_test)
    tn, fp, fn, tp = confusion_matrix(yc_test, cls_model.predict(X_test)).ravel()
    reg_test = reg_metrics(reg_model, X_test, yr_test)
    base_cls_test = clf_metrics(classifiers["Baseline (always 'not at risk')"].fit(X_trval, yc_trval), X_test, yc_test)
    base_reg_test = reg_metrics(regressors["Baseline (predict the average)"].fit(X_trval, yr_trval), X_test, yr_test)

    os.makedirs(MODELS, exist_ok=True)
    joblib.dump(cls_model, os.path.join(MODELS, "risk_classifier.joblib"))
    joblib.dump(reg_model, os.path.join(MODELS, "grade_regressor.joblib"))

    metrics = {
        "trained_on": date.today().isoformat(),
        "sklearn_version": sklearn.__version__,
        "dataset": "UCI Student Performance (Portuguese course), student-por.csv",
        "rows_used": int(len(df)), "rows_dropped": int(dropped),
        "features": FEATURES,
        "risk_definition": f"final grade below {RISK_THRESHOLD_PCT:.0f}%",
        "split": {"train": int(len(X_train)), "validation": int(len(X_val)), "test": int(len(X_test)), "seed": SEED},
        "eda": eda_stats,
        "classification": {"validation": cls_val, "selected": best_cls,
                           "cv_f1_mean": round(float(cls_cv.mean()), 4), "cv_f1_std": round(float(cls_cv.std()), 4),
                           "test": cls_test, "test_baseline": base_cls_test,
                           "test_confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}},
        "regression": {"validation": reg_val, "selected": best_reg, "test": reg_test, "test_baseline": base_reg_test},
    }
    with open(os.path.join(MODELS, "metrics.json"), "w") as fh:
        json.dump(metrics, fh, indent=2)
    write_model_card(metrics)
    print(json.dumps({"risk": [best_cls, cls_test], "grade": [best_reg, reg_test]}, indent=2))


def write_model_card(m):
    c, r = m["classification"], m["regression"]
    rows_c = "\n".join(f"| {n} | {v['accuracy']:.3f} | {v['precision']:.3f} | {v['recall']:.3f} | {v['f1']:.3f} |"
                       for n, v in c["validation"].items())
    rows_r = "\n".join(f"| {n} | {v['mae']:.2f} | {v['rmse']:.2f} | {v['r2']:.3f} |" for n, v in r["validation"].items())
    text = f"""# EduPredict model card

*Generated automatically by `ml/edupredict/train.py` on {m['trained_on']} (scikit-learn {m['sklearn_version']}).
Every number below is measured; nothing is typed by hand.*

## Data
- {m['dataset']} – {m['rows_used']} students ({m['rows_dropped']} rows dropped for missing values).
- Split: {m['split']['train']} train / {m['split']['validation']} validation / {m['split']['test']} test (seed {m['split']['seed']}, stratified).
- At-risk students: {m['eda']['at_risk_count']} ({m['eda']['at_risk_share']*100:.1f}%). Risk = {m['risk_definition']}.
- Features used: {', '.join(m['features'])} (the two things the app can collect from a B.Tech student).
- Correlation with final grade: {m['eda']['correlation_with_final_pct']}

## Task 1: at-risk classification
Validation results (used only to choose the model):

| Model | Accuracy | Precision | Recall | F1 |
|---|---|---|---|---|
{rows_c}

**Selected: {c['selected']}** (highest validation F1; ties go to the simpler model). 5-fold CV F1 on train+validation: {c['cv_f1_mean']:.3f} ± {c['cv_f1_std']:.3f}.

**Test set (used once):** accuracy {c['test']['accuracy']:.3f}, precision {c['test']['precision']:.3f},
recall {c['test']['recall']:.3f}, F1 {c['test']['f1']:.3f}, ROC-AUC {c['test'].get('roc_auc', float('nan')):.3f}.
Confusion matrix: TN {c['test_confusion']['tn']}, FP {c['test_confusion']['fp']}, FN {c['test_confusion']['fn']}, TP {c['test_confusion']['tp']}.
Baseline on test: accuracy {c['test_baseline']['accuracy']:.3f}, F1 {c['test_baseline']['f1']:.3f}.

## Task 2: final-grade regression
| Model | MAE (% points) | RMSE | R² |
|---|---|---|---|
{rows_r}

**Selected: {r['selected']}** (lowest validation MAE).
**Test set:** MAE {r['test']['mae']:.2f}, RMSE {r['test']['rmse']:.2f}, R² {r['test']['r2']:.3f}
(baseline MAE {r['test_baseline']['mae']:.2f}, R² {r['test_baseline']['r2']:.3f}).

## Limitations (honest)
- The data is from Portuguese secondary schools, not Indian engineering colleges. Use predictions as rough,
  **experimental** estimates only.
- The test set has only {m['split']['test']} students, so the scores can move by several points with a different split.
- {m['eda']['zero_final_grade_rows']} students have a final grade of 0 (likely did not sit the exam); they are kept as real outcomes.
- The model knows only internal marks and past failures. It cannot see effort, health or anything else.
"""
    with open(os.path.join(HERE, "MODEL_CARD.md"), "w") as fh:
        fh.write(text)


if __name__ == "__main__":
    main()
