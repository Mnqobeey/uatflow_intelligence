import pandas as pd

from uatflow.column_mapping import apply_column_mapping, infer_column_mapping


def test_maps_test_case_id_to_canonical_field():
    mapping = infer_column_mapping(["Sprint", "Test Case ID", "Status"])

    assert mapping["test_case_id"] == "Test Case ID"


def test_maps_tc_id_to_canonical_field():
    mapping = infer_column_mapping(["TC ID", "Expected Result"])

    assert mapping["test_case_id"] == "TC ID"


def test_maps_expected_output_to_expected_result():
    mapping = infer_column_mapping(["Expected Output", "Actual"])

    assert mapping["expected_result"] == "Expected Output"


def test_apply_mapping_keeps_unmapped_columns():
    df = pd.DataFrame({"Test Case ID": ["TC_001"], "Custom Notes": ["Check after release"]})
    mapping = infer_column_mapping(list(df.columns))

    normalized = apply_column_mapping(df, mapping)

    assert "test_case_id" in normalized.columns
    assert "Custom Notes" in normalized.columns
    assert normalized.loc[0, "Custom Notes"] == "Check after release"


def test_workspace_maps_to_module():
    mapping = infer_column_mapping(["Workspace", "Test Case ID", "Status"])

    assert mapping["module"] == "Workspace"


def test_test_cycle_maps_to_sprint():
    mapping = infer_column_mapping(["Test Cycle", "TC ID", "Status"])

    assert mapping["sprint"] == "Test Cycle"


def test_assignee_maps_to_tester():
    mapping = infer_column_mapping(["Assignee", "Status", "Test Case ID"])

    assert mapping["tester"] == "Assignee"
