"""Small bilingual multinomial Naive Bayes classifier for event type."""
from collections import Counter, defaultdict
from math import exp, log
import re
import unicodedata

ARABIC_FORMS = str.maketrans("أإآٱىـ", "ااااي ")


def tokens(text):
    folded = unicodedata.normalize("NFKD", text.casefold()).translate(ARABIC_FORMS)
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+", folded, flags=re.UNICODE)


class EventModel:
    def __init__(self, examples):
        self.documents = Counter()
        self.terms = defaultdict(Counter)
        for row in examples:
            label = row["category"]
            self.documents[label] += 1
            self.terms[label].update(tokens(row["text"]))
        if len(self.documents) < 2 or "other" not in self.documents:
            raise ValueError("Training requires at least two categories including 'other'")
        self.vocabulary = set().union(*self.terms.values())
        self.totals = {key: counts.total() for key, counts in self.terms.items()}

    def predict(self, text):
        words = Counter(word for word in tokens(text) if word in self.vocabulary)
        scores = {}
        for label, count in self.documents.items():
            denominator = self.totals[label] + len(self.vocabulary)
            scores[label] = log(count / self.documents.total()) + sum(
                n * log((self.terms[label][word] + 1) / denominator)
                for word, n in words.items()
            )
        label = max(sorted(scores), key=scores.get)
        strength = 1 / sum(exp(value - scores[label]) for value in scores.values())
        return label, strength
