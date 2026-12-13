import json
from pathlib import Path

from app.services import project_store as store


def test_approval():

    result = json.loads(
        Path("datasets/meeting-a-result.json")
        .read_text(encoding="utf-8")
    )

    test_ids = []

    try:

        project_id = store.save_project(result)
        test_ids.append(project_id)

        project = store.get_project(project_id)

        assert project["approval_status"] == "pending_approval"
        print("PASS: Project saved with pending approval")

        try:
            store.get_client_proposal(project_id)
        except PermissionError:
            print("PASS: Unapproved proposal blocked")
        else:
            raise AssertionError("Approval gate failed")

        store.approve_project(
            project_id,
            "Test Reviewer"
        )

        proposal = store.get_client_proposal(project_id)

        assert proposal["approval_status"] == "approved"
        print("PASS: Approved proposal released")

        try:
            store.approve_project(
                project_id,
                "Test Reviewer"
            )
        except ValueError:
            print("PASS: Duplicate approval blocked")
        else:
            raise AssertionError("Duplicate approval allowed")

        rejected_id = store.save_project(result)
        test_ids.append(rejected_id)

        store.reject_project(rejected_id)

        try:
            store.get_client_proposal(rejected_id)
        except PermissionError:
            print("PASS: Rejected proposal blocked")
        else:
            raise AssertionError("Rejected proposal released")

    finally:

        if test_ids:

            with store.get_connection() as conn:

                cursor = conn.cursor()

                cursor.executemany(
                    "DELETE FROM projects WHERE id = %s",
                    [(project_id,) for project_id in test_ids]
                )

                cursor.close()

            print("PASS: Test records cleaned up")

    print("\nAll MySQL approval tests passed")


if __name__ == "__main__":
    test_approval()