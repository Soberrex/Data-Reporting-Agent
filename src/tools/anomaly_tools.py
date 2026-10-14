"""
src/tools/anomaly_tools.py
Statistical anomaly detection tools using Scikit-Learn (Isolation Forest) and Z-Score statistics.
Detects outliers in time-series and multi-dimensional metrics.
"""

from typing import Dict, Any, List
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

def detect_zscore_anomalies(data: List[Dict[str, Any]], value_col: str, time_col: str, threshold: float = 2.5) -> Dict[str, Any]:
    """
    Detects statistical outliers in a 1D time-series using moving Z-score.
    
    Args:
        data: List of dict records containing time and metric values.
        value_col: Name of numeric column to analyze.
        time_col: Name of date/time column.
        threshold: Number of standard deviations to trigger an anomaly alert (default: 2.5).
        
    Returns:
        dict: Summary of anomalies found, anomaly records, and baseline metrics.
    """
    if not data or len(data) < 4:
        return {"anomaly_detected": False, "anomalies": [], "message": "Insufficient data points for statistical analysis."}

    df = pd.DataFrame(data)
    if value_col not in df.columns or time_col not in df.columns:
        return {"anomaly_detected": False, "anomalies": [], "message": f"Required columns '{value_col}' or '{time_col}' missing."}

    values = pd.to_numeric(df[value_col], errors="coerce").fillna(0)
    mean_val = values.mean()
    std_val = values.std()

    if std_val == 0:
        return {"anomaly_detected": False, "anomalies": [], "message": "Zero variance in dataset."}

    z_scores = (values - mean_val) / std_val
    anomalies_mask = np.abs(z_scores) >= threshold

    anomalies = []
    for idx in df[anomalies_mask].index:
        anomalies.append({
            "timestamp": str(df.loc[idx, time_col]),
            "observed_value": float(values.loc[idx]),
            "baseline_mean": round(float(mean_val), 2),
            "z_score": round(float(z_scores.loc[idx]), 2),
            "deviation_pct": round(((float(values.loc[idx]) - mean_val) / mean_val) * 100, 2),
            "type": "SPIKE" if z_scores.loc[idx] > 0 else "DROP"
        })

    return {
        "anomaly_detected": len(anomalies) > 0,
        "count": len(anomalies),
        "anomalies": anomalies,
        "baseline_mean": round(float(mean_val), 2),
        "baseline_std": round(float(std_val), 2)
    }

def detect_multivariate_anomalies(data: List[Dict[str, Any]], feature_cols: List[str], contamination: float = 0.05) -> Dict[str, Any]:
    """
    Detects multivariate anomalies using Scikit-Learn Isolation Forest.
    """
    if not data or len(data) < 10:
        return {"anomaly_detected": False, "anomalies": [], "message": "Insufficient records for Isolation Forest."}

    df = pd.DataFrame(data)
    available_cols = [c for c in feature_cols if c in df.columns]
    if len(available_cols) < 2:
        return {"anomaly_detected": False, "anomalies": [], "message": "At least 2 feature columns required for multivariate analysis."}

    X = df[available_cols].apply(pd.to_numeric, errors="coerce").fillna(0)
    
    iso = IsolationForest(contamination=contamination, random_state=42)
    preds = iso.fit_predict(X) # -1 is anomaly, 1 is normal
    
    anomaly_indices = np.where(preds == -1)[0]
    anomalies = [data[i] for i in anomaly_indices]

    return {
        "anomaly_detected": len(anomalies) > 0,
        "count": len(anomalies),
        "anomalies": anomalies[:10], # Return top 10
        "algorithm": "IsolationForest"
    }
