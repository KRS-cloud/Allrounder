# EduPredict model card

*Generated automatically by `ml/edupredict/train.py` on 2026-12-16 (scikit-learn 1.10.0).
Every number below is measured; nothing is typed by hand.*

## Data
- UCI Student Performance (Portuguese course), student-por.csv – 649 students (0 rows dropped for missing values).
- Split: 389 train / 130 validation / 130 test (seed 42, stratified).
- At-risk students: 100 (15.4%). Risk = final grade below 50%.
- Features used: internal_pct, past_failures (the two things the app can collect from a B.Tech student).
- Correlation with final grade: {'internal_pct': 0.905, 'past_failures': -0.393, 'absences': -0.091, 'studytime': 0.25}

## Task 1: at-risk classification
Validation results (used only to choose the model):

| Model | Accuracy | Precision | Recall | F1 |
|---|---|---|---|---|
| Baseline (always 'not at risk') | 0.846 | 0.000 | 0.000 | 0.000 |
| Logistic Regression | 0.923 | 0.679 | 0.950 | 0.792 |
| Decision Tree | 0.931 | 0.720 | 0.900 | 0.800 |
| Random Forest | 0.931 | 0.720 | 0.900 | 0.800 |
| Gradient Boosting | 0.931 | 0.720 | 0.900 | 0.800 |

**Selected: Decision Tree** (highest validation F1; ties go to the simpler model). 5-fold CV F1 on train+validation: 0.758 ± 0.061.

**Test set (used once):** accuracy 0.877, precision 0.562,
recall 0.900, F1 0.692, ROC-AUC 0.933.
Confusion matrix: TN 96, FP 14, FN 2, TP 18.
Baseline on test: accuracy 0.846, F1 0.000.

## Task 2: final-grade regression
| Model | MAE (% points) | RMSE | R² |
|---|---|---|---|
| Baseline (predict the average) | 12.78 | 16.63 | -0.003 |
| Linear Regression | 4.31 | 6.55 | 0.845 |
| Decision Tree | 4.39 | 6.58 | 0.843 |
| Random Forest | 4.34 | 6.43 | 0.850 |
| Gradient Boosting | 4.30 | 6.37 | 0.853 |

**Selected: Gradient Boosting** (lowest validation MAE).
**Test set:** MAE 5.07, RMSE 8.47, R² 0.774
(baseline MAE 13.00, R² -0.000).

## Limitations (honest)
- The data is from Portuguese secondary schools, not Indian engineering colleges. Use predictions as rough,
  **experimental** estimates only.
- The test set has only 130 students, so the scores can move by several points with a different split.
- 15 students have a final grade of 0 (likely did not sit the exam); they are kept as real outcomes.
- The model knows only internal marks and past failures. It cannot see effort, health or anything else.
