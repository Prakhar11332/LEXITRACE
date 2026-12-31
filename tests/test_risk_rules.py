"""Unit tests for Module 2 risk severity rules and rule-match explanation labels."""

from lexitrace.module2.analyze import _build_explanation, _determine_risk_level


def test_exclusion_of_indirect_damages_is_not_high():
    text = (
        "Neither party shall be liable for indirect, incidental, or consequential damages "
        "arising out of this Agreement."
    )
    assert _determine_risk_level("Liability", 0.90, text, one_sided=False) == "Medium"


def test_in_no_event_exclusion_is_not_high():
    text = "In no event shall Provider be liable for any consequential or special damages."
    assert _determine_risk_level("Liability", 0.85, text, one_sided=False) == "Medium"


def test_cap_with_including_without_limitation_is_not_high():
    text = (
        "Total aggregate liability shall not exceed $50,000 for all claims, "
        "including, without limitation, claims arising from breach of warranty."
    )
    assert _determine_risk_level("Liability", 0.92, text, one_sided=False) == "Medium"


def test_indemnity_including_without_limitation_is_not_escalated():
    text = (
        "Each party agrees to indemnify the other for losses, including without limitation "
        "reasonable legal expenses, resulting from its breach."
    )
    assert _determine_risk_level("Indemnity", 0.78, text, one_sided=False) == "Medium"


def test_uncapped_and_liquidated_damages_stay_high():
    assert (
        _determine_risk_level(
            "Liability",
            0.80,
            "Provider shall have uncapped and unlimited liability for breach.",
            one_sided=False,
        )
        == "High"
    )
    assert (
        _determine_risk_level(
            "Liability",
            0.80,
            "Customer shall pay liquidated damages of $10,000 per breach.",
            one_sided=False,
        )
        == "High"
    )


def test_affirmative_consequential_damages_stays_high():
    text = "Contractor is responsible for all indirect damages and consequential losses."
    assert _determine_risk_level("Liability", 0.80, text, one_sided=False) == "High"


def test_high_confidence_generic_liability_is_not_blindly_high():
    text = "This section governs allocation of liability between the parties."
    assert _determine_risk_level("Liability", 0.88, text, one_sided=False) == "Medium"


def test_rule_based_explanation_shows_rule_match_not_percent():
    expl = _build_explanation(
        category="Indemnity",
        risk_level="Medium",
        confidence=0.78,
        key_terms=["indemnify"],
        source="rule",
        one_sided=False,
        one_sided_reason="",
    )
    assert "Rule match" in expl
    assert "%" not in expl

    ml_expl = _build_explanation(
        category="Liability",
        risk_level="Medium",
        confidence=0.79,
        key_terms=["not exceed"],
        source="ml",
        one_sided=False,
        one_sided_reason="",
    )
    assert "79% confidence" in ml_expl
