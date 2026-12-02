import json
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from generative_ai.data_access.runbook_data import RunbookData

RUNBOOKS = RunbookData().read_runbooks()


class Retriever:
    def __init__(self):
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        self.index = self.vectorizer.fit_transform(
            [r["title"] + " " + r["symptoms"] + " " + r["procedure"] for r in RUNBOOKS]
        )

    def search(self, query, limit=3):
        scores = (self.index @ self.vectorizer.transform([query]).T).toarray().ravel()
        return [
            dict(RUNBOOKS[i], retrieval_score=round(float(scores[i]), 4))
            for i in np.argsort(-scores)[:limit]
        ]
