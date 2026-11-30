import pytest

from app.faults import FAULTS
from tests.test_setup02_repository import _analysis, _user, repo


@pytest.mark.parametrize("lift", ["bicep_curl", "push_up", "lateral_raise"])
def test_expansion_repositories_accept_new_exercises_and_seed_their_faults(repo, lift):
    user = _user(repo)
    analysis = repo.get_analysis(_analysis(repo, user, lift))
    assert repo.get_upload(analysis.upload_id).lift == analysis.lift == lift
    assert [row.id for row in repo.list_analyses_for_user(user, lift=lift)] == [analysis.id]
    assert [fault for fault in repo.list_faults() if fault.lift == lift] == list(FAULTS[lift])
    admin = _user(repo, "coach@virginia.edu", admin=True)
    entry = repo.create_moderation_entry(upload_id=analysis.upload_id, analysis_ids=[analysis.id], lift=lift,
                                         owner_id=user, removed_by=admin, reason="off_topic", note=None)
    assert entry.lift == lift
