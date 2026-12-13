"""
Hybrid Precedent Matching Engine combining:
1. Token overlap / Keyword matching
2. RapidFuzz fuzzy string similarity (token_set_ratio + partial_ratio)
3. TF-IDF vector similarity for distinctive keyword weighting
"""

import math
from typing import Any, Dict, List, Optional
from rapidfuzz import fuzz
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .normaliser import TextNormaliser


class HybridMatcher:
    def __init__(self, normaliser: Optional[TextNormaliser] = None):
        self.normaliser = normaliser or TextNormaliser()
        self.precedents: List[Dict[str, Any]] = []
        self.corpus_cleaned: List[str] = []
        self.tfidf_vectorizer: Optional[TfidfVectorizer] = None
        self.tfidf_matrix = None

    def fit(self, precedents: List[Dict[str, Any]]) -> None:
        """
        Fits TF-IDF and caches precedents for quick search.
        Filters out 'do_not_use' precedents.
        """
        self.precedents = [p for p in precedents if p.get("precedent_status") != "do_not_use"]
        self.corpus_cleaned = []

        for p in self.precedents:
            cleaned = p.get("cleaned_text")
            if not cleaned:
                raw = f"{p.get('payee', '')} {p.get('description', '')}".strip()
                cleaned = self.normaliser.clean(raw)
                p["cleaned_text"] = cleaned
            self.corpus_cleaned.append(cleaned)

        if len(self.corpus_cleaned) > 0 and any(len(c.strip()) > 0 for c in self.corpus_cleaned):
            try:
                # Fit TF-IDF on token n-grams (1, 2) to capture distinct multi-words
                self.tfidf_vectorizer = TfidfVectorizer(
                    ngram_range=(1, 2),
                    min_df=1,
                    token_pattern=r"(?u)\b\w+\b"
                )
                self.tfidf_matrix = self.tfidf_vectorizer.fit_transform(self.corpus_cleaned)
            except Exception:
                self.tfidf_vectorizer = None
                self.tfidf_matrix = None
        else:
            self.tfidf_vectorizer = None
            self.tfidf_matrix = None

    def search(
        self,
        query: str,
        top_k: int = 20,
        min_score: float = 30.0
    ) -> List[Dict[str, Any]]:
        """
        Searches precedents using hybrid fuzzy + keyword + TF-IDF matching.
        Returns top_k matches above min_score.
        """
        if not self.precedents:
            return []

        cleaned_query = self.normaliser.clean(query)
        if not cleaned_query:
            # Fall back to raw lowercase stripped
            cleaned_query = query.lower().strip()
            if not cleaned_query:
                return []

        query_tokens = set(cleaned_query.split())

        # Compute TF-IDF cosine similarities if vectorizer is fit
        tfidf_scores = [0.0] * len(self.precedents)
        if self.tfidf_vectorizer is not None and self.tfidf_matrix is not None:
            try:
                q_vec = self.tfidf_vectorizer.transform([cleaned_query])
                sims = cosine_similarity(q_vec, self.tfidf_matrix).flatten()
                tfidf_scores = [float(s * 100.0) for s in sims]
            except Exception:
                tfidf_scores = [0.0] * len(self.precedents)

        candidates: List[Dict[str, Any]] = []

        for idx, p in enumerate(self.precedents):
            cand_cleaned = self.corpus_cleaned[idx]
            cand_tokens = set(cand_cleaned.split())

            # 1. Keyword / Token overlap score
            if query_tokens and cand_tokens:
                intersection = query_tokens.intersection(cand_tokens)
                # Overlap weighted by query token presence
                token_overlap = (len(intersection) / len(query_tokens)) * 100.0
            else:
                token_overlap = 0.0

            # 2. RapidFuzz Fuzzy scores
            # token_set_ratio is resilient to word re-ordering and extra words
            fuzzy_set = fuzz.token_set_ratio(cleaned_query, cand_cleaned)
            # partial_ratio detects if a key vendor is a substring of bank narrative
            fuzzy_part = fuzz.partial_ratio(cleaned_query, cand_cleaned)
            fuzzy_score = (0.65 * fuzzy_set) + (0.35 * fuzzy_part)

            # 3. TF-IDF score
            tfidf_score = tfidf_scores[idx] if idx < len(tfidf_scores) else 0.0

            # Combined hybrid similarity
            if self.tfidf_vectorizer is not None and tfidf_score > 0:
                combined_score = (0.40 * fuzzy_score) + (0.35 * tfidf_score) + (0.25 * token_overlap)
            else:
                combined_score = (0.70 * fuzzy_score) + (0.30 * token_overlap)

            # Extra weight for precedents marked "Confirmed correct"
            if p.get("precedent_status") == "confirmed":
                combined_score = min(100.0, combined_score * 1.20)

            if combined_score >= min_score:
                cand_copy = dict(p)
                cand_copy["similarity"] = round(combined_score, 1)
                cand_copy["fuzzy_score"] = round(fuzzy_score, 1)
                cand_copy["tfidf_score"] = round(tfidf_score, 1)
                cand_copy["token_overlap"] = round(token_overlap, 1)
                candidates.append(cand_copy)

        # Sort descending by similarity
        candidates.sort(key=lambda x: x["similarity"], reverse=True)
        return candidates[:top_k]
