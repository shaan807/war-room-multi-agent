from typing import Any, Dict, List


def analyze_release_notes(release_notes: Dict[str, Any]) -> Dict[str, Any]:
    risks: List[str] = release_notes.get("known_risks", [])
    feature = release_notes.get("feature", "Unknown Feature")
    impacted_surfaces = release_notes.get("impacted_surfaces", [])

    return {
        "feature": feature,
        "risk_count": len(risks),
        "known_risks": risks,
        "impacted_surfaces": impacted_surfaces,
    }
