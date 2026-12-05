"""Specification completeness checks for Phase 3 documentation artifacts."""

import re
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"

REQUIRED_DOC_FILES = (
    "requirements.md",
    "compliance_policies.md",
    "system_invariants.md",
    "architecture_decisions.md",
)


def test_required_specification_docs_exist() -> None:
    """Verify all four Phase 3 specification documents exist and contain content."""
    for filename in REQUIRED_DOC_FILES:
        doc_path = DOCS_DIR / filename
        assert doc_path.is_file(), f"Missing specification document: docs/{filename}"
        assert len(doc_path.read_text(encoding="utf-8").strip()) > 200, (
            f"Specification document docs/{filename} appears incomplete"
        )


def test_compliance_policies_rule_structure() -> None:
    """Verify 10-15 rules are defined and each rule documents all 6 required fields."""
    content = (DOCS_DIR / "compliance_policies.md").read_text(encoding="utf-8")

    # Expect at least 10 and at most 15 primary rule sections (POL-001 .. POL-014).
    rule_sections = re.split(r"(?=^### Rule `POL-\d{3}`)", content, flags=re.MULTILINE)
    rules = [sec for sec in rule_sections if sec.startswith("### Rule `POL-")]
    assert 10 <= len(rules) <= 15, f"Expected 10-15 rules, found {len(rules)}"

    required_fields = (
        "**Rule ID:**",
        "**Description:**",
        "**Preconditions:**",
        "**Detection Method:**",
        "**Expected Outcome:**",
        "**Edge Cases:**",
    )
    for rule in rules:
        header = rule.splitlines()[0]
        for field in required_fields:
            assert field in rule, f"Rule '{header}' is missing required field '{field}'"

    for verdict in ("`PASS`", "`FAIL`", "`REVIEW`"):
        assert verdict in content, f"Missing verdict definition {verdict}"
    for severity in ("`CRITICAL`", "`HIGH`", "`MEDIUM`", "`LOW`"):
        assert severity in content, f"Missing severity level {severity}"


def test_system_invariants_coverage() -> None:
    """Verify domain invariants (INV-001..006) and system invariants (SYS-001..010) are defined."""
    content = (DOCS_DIR / "system_invariants.md").read_text(encoding="utf-8")

    for i in range(1, 7):
        inv_id = f"INV-{i:03d}"
        assert inv_id in content, f"Missing domain invariant {inv_id}"

    for i in range(1, 11):
        sys_id = f"SYS-{i:03d}"
        assert sys_id in content, f"Missing platform invariant {sys_id}"
