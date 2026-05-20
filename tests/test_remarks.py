from uatflow.remarks import generate_defect_draft, generate_remark


def test_generates_pass_remark():
    row = {"scenario": "Login with valid credentials", "_has_evidence": True}

    remark = generate_remark(row, status="Pass")

    assert "Verified successfully" in remark
    assert "works as expected" in remark
    assert "Evidence captured" in remark


def test_generates_fail_remark_with_expected_and_actual():
    row = {
        "scenario": "Submit replace credit card request",
        "expected_result": "Request is submitted.",
        "actual_result": "Submit button remains disabled.",
        "defect_reference": "",
    }

    remark = generate_remark(row, status="Fail")

    assert "Validation failed" in remark
    assert "Expected: Request is submitted." in remark
    assert "Actual: Submit button remains disabled." in remark
    assert "Defect reference: Pending." in remark


def test_generates_blocked_remark():
    row = {"scenario": "Download statement", "actual_result": "Environment is unavailable."}

    remark = generate_remark(row, status="Blocked")

    assert "Execution blocked" in remark
    assert "Environment is unavailable" in remark


def test_generates_defect_draft():
    row = {
        "module": "Credit Card",
        "scenario": "Submit replace credit card request",
        "steps": "Open Cards and submit replacement request.",
        "expected_result": "Request is submitted.",
        "actual_result": "Submit button remains disabled.",
        "evidence_reference": "",
    }

    draft = generate_defect_draft(row)

    assert draft["Defect title"] == "Credit Card: Submit replace credit card request"
    assert draft["Expected result"] == "Request is submitted."
    assert draft["Actual result"] == "Submit button remains disabled."
    assert draft["Suggested severity"] == "High"
