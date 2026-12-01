"""Classifier-only metrics and Wilson score intervals for small benchmark counts."""
from math import sqrt

EVENT_TYPES = ("appointment", "award", "speaking", "ai_adoption", "other")


def wilson(correct, total):
    if not total:
        return None
    z = 1.959963984540054
    rate = correct / total
    denominator = 1 + z*z / total
    center = (rate + z*z / (2*total)) / denominator
    half_width = z * sqrt(rate*(1-rate)/total + z*z/(4*total*total)) / denominator
    return [round(max(0, center-half_width), 6), round(min(1, center+half_width), 6)]


def classifier_scores(pairs):
    matrix = {label: {prediction: 0 for prediction in EVENT_TYPES} for label in EVENT_TYPES}
    for expected, predicted in pairs:
        matrix[expected][predicted] += 1
    correct = sum(matrix[label][label] for label in EVENT_TYPES)
    total = sum(sum(row.values()) for row in matrix.values())
    return {
        "total": total, "correct": correct, "accuracy": correct / total if total else None,
        "wilson_95": wilson(correct, total),
        "by_class": {
            label: {"correct": row[label], "total": sum(row.values()),
                    "accuracy": row[label] / sum(row.values()) if sum(row.values()) else None}
            for label, row in matrix.items()
        },
        "confusion_matrix": matrix,
    }
