from backend.models.learning import FailureRecord
from backend.storage.database import SQLiteDatabase
from backend.storage.repositories.failures import FailureRepository


def test_failure_repository_survives_new_repository_instance(tmp_path) -> None:
    database = SQLiteDatabase(tmp_path / "learning.sqlite3")
    repository = FailureRepository(database)
    payload = {"failure_id": "f-1", "run_id": "r-1", "scenario_id": "s-1"}
    repository.save("f-1", payload)
    recovered = FailureRepository(SQLiteDatabase(tmp_path / "learning.sqlite3")).list()
    assert recovered[0]["failure_id"] == "f-1"
    assert "samples" not in str(recovered[0])
