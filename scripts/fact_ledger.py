"""Simple claim ledger with explicit uncertainty; fiction is labeled as such."""
from __future__ import annotations
import re


def build_fact_ledger(script: str, *, fictional: bool = True) -> dict:
    sentences=[s.strip() for s in re.split(r"(?<=[.!?])\s+", script) if s.strip()]
    entries=[]
    for i,s in enumerate(sentences,1):
        factual=bool(re.search(r"\b(always|never|first|only|official|real|percent|million|guaranteed|proves|causes)\b|\b\d+\b",s,re.I))
        entries.append({"id":i,"claim":s,"type":"fictional_story_element" if fictional else ("claim_needs_source" if factual else "narrative_statement"),"source":None,"confidence":"not independently verified" if factual and not fictional else "creative content","review_required":bool(factual and not fictional)})
    return {"fictional":fictional,"disclosure_recommended":fictional,"entries":entries,"note":"Automated scan is not fact verification; humans must verify factual claims."}
