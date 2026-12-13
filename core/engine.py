"""
Consensus Suggestion and Decision Engine for BAS Preparation.
Aggregates candidate precedents by (Category, Tax Code) pairs, detects mixed treatments,
computes client consensus ratios and confidence, and prepares evidence tables.
"""

from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd

from .matcher import HybridMatcher


class SuggestionEngine:
    def __init__(self, matcher: HybridMatcher):
        self.matcher = matcher

    def recommend(
        self,
        query: str,
        min_score: float = 35.0,
        min_confidence: float = 35.0
    ) -> Dict[str, Any]:
        """
        Analyzes query description and produces one clear recommendation with alternatives and evidence.
        """
        if not query or not query.strip():
            return {
                "status": "empty_query",
                "message": "Please enter a transaction description.",
                "has_precedent": False
            }

        matches = self.matcher.search(query, top_k=25, min_score=min_score)

        if not matches:
            return {
                "status": "no_precedent",
                "message": "No reliable precedent found for this transaction.",
                "has_precedent": False,
                "matches": []
            }

        # Calculate total distinct clients in the match set
        all_matched_clients = set(m["client_id"] for m in matches)
        total_matched_clients_count = len(all_matched_clients)

        # Group matches by (Category, Tax Code) pair
        groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
        for m in matches:
            pair = (m["category"], m["tax_code"])
            groups[pair].append(m)

        # Score each candidate pair
        candidate_pairs = []
        for (category, tax_code), group_matches in groups.items():
            distinct_clients = set(m["client_id"] for m in group_matches)
            client_count = len(distinct_clients)
            avg_similarity = sum(m["similarity"] for m in group_matches) / len(group_matches)
            confirmed_count = sum(1 for m in group_matches if m.get("precedent_status") == "confirmed")

            # Client consensus ratio
            client_ratio = client_count / max(1, total_matched_clients_count)

            # Composite ranking score:
            # 45% Client consensus + 40% Similarity + 15% Confirmed bonus
            composite_score = (client_ratio * 45.0) + ((avg_similarity / 100.0) * 40.0) + min(15.0, confirmed_count * 5.0)

            candidate_pairs.append({
                "category": category,
                "tax_code": tax_code,
                "client_count": client_count,
                "total_matched_clients": total_matched_clients_count,
                "client_ratio": client_ratio,
                "avg_similarity": round(avg_similarity, 1),
                "confirmed_count": confirmed_count,
                "composite_score": composite_score,
                "evidence": group_matches,
                "match_count": len(group_matches)
            })

        # Sort candidate pairs descending by composite score
        candidate_pairs.sort(key=lambda x: (x["composite_score"], x["client_count"], x["avg_similarity"]), reverse=True)

        top_choice = candidate_pairs[0]

        # Calculate overall confidence percentage (0 - 100)
        # Combines top similarity, consensus ratio, and repeat client evidence
        confidence = (top_choice["avg_similarity"] * 0.50) + (top_choice["client_ratio"] * 40.0) + min(10.0, top_choice["confirmed_count"] * 5.0)
        confidence = min(99.0, max(15.0, round(confidence, 1)))

        if confidence < min_confidence or top_choice["avg_similarity"] < min_score:
            return {
                "status": "low_confidence",
                "message": "No reliable precedent (match confidence below threshold).",
                "has_precedent": False,
                "top_choice": top_choice,
                "matches": matches
            }

        # Check for Mixed Treatment:
        # 1. Same category with differing tax codes across clients
        tax_codes_for_top_cat = defaultdict(set)
        for cp in candidate_pairs:
            if cp["category"].lower() == top_choice["category"].lower():
                for m in cp["evidence"]:
                    tax_codes_for_top_cat[m["tax_code"]].add(m["client_id"])

        mixed_warning = None
        if len(tax_codes_for_top_cat) > 1:
            split_details = [f"{len(clients)} clients '{tc}'" for tc, clients in tax_codes_for_top_cat.items()]
            mixed_warning = f"Mixed tax treatment detected: {', '.join(split_details)}. Check supplier invoice or GST registration."

        # Alternatives (up to 2)
        alternatives = []
        for alt in candidate_pairs[1:3]:
            alternatives.append({
                "category": alt["category"],
                "tax_code": alt["tax_code"],
                "client_ratio_str": f"used by {alt['client_count']} of {alt['total_matched_clients']} clients",
                "avg_similarity": alt["avg_similarity"],
                "evidence": alt["evidence"]
            })

        client_ratio_str = f"used by {top_choice['client_count']} of {top_choice['total_matched_clients']} clients"
        recommendation_str = f"{top_choice['category']} | {top_choice['tax_code']}"

        return {
            "status": "success",
            "has_precedent": True,
            "category": top_choice["category"],
            "tax_code": top_choice["tax_code"],
            "copy_text": recommendation_str,
            "client_ratio_str": client_ratio_str,
            "confidence": confidence,
            "summary_line": f"{top_choice['category']} | {top_choice['tax_code']} | {client_ratio_str} | {confidence}% confidence",
            "mixed_warning": mixed_warning,
            "alternatives": alternatives,
            "evidence": matches,
            "top_candidate": top_choice,
        }

    def process_batch(
        self,
        descriptions: List[str],
        min_score: float = 35.0,
        min_confidence: float = 35.0
    ) -> pd.DataFrame:
        """
        Processes a batch of transaction descriptions and returns a structured pandas DataFrame.
        """
        results = []
        for desc in descriptions:
            desc = str(desc).strip()
            if not desc:
                continue
            rec = self.recommend(desc, min_score=min_score, min_confidence=min_confidence)
            if rec.get("has_precedent"):
                alt_str = ""
                if rec.get("alternatives"):
                    first_alt = rec["alternatives"][0]
                    alt_str = f"{first_alt['category']} | {first_alt['tax_code']} ({first_alt['client_ratio_str']})"

                results.append({
                    "Input Description": desc,
                    "Suggested Category": rec["category"],
                    "Suggested Tax Code": rec["tax_code"],
                    "Confidence": f"{rec['confidence']}%",
                    "Precedent": rec["client_ratio_str"],
                    "Warning": rec.get("mixed_warning") or "None",
                    "Alternative": alt_str
                })
            else:
                results.append({
                    "Input Description": desc,
                    "Suggested Category": "No reliable precedent",
                    "Suggested Tax Code": "N/A",
                    "Confidence": "N/A",
                    "Precedent": "0 matches",
                    "Warning": rec.get("message", "No match"),
                    "Alternative": ""
                })

        return pd.DataFrame(results)
