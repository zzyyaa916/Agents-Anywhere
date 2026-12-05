from test_task_groups import api, create, setup

__all__ = ["api", "setup"]


def test_board_phase_patch_is_persisted_and_read_back(setup):
    s = setup
    row = create(s)

    patched = s.client.patch(
        f"/api/v2/task-groups/{row['id']}/phase",
        headers=s.headers,
        json={"phase": "done"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["manualPhase"] == "done"

    reread = s.client.get(f"/api/v2/task-groups/{row['id']}", headers=s.headers)
    assert reread.status_code == 200, reread.text
    assert reread.json()["manualPhase"] == "done"

    board = s.client.get("/api/v2/task-groups/board", headers=s.headers)
    assert board.status_code == 200, board.text
    card = next(
        card
        for column in board.json()["columns"]
        for card in column["cards"]
        if card["id"] == row["id"]
    )
    assert card["boardColumn"] == "done"


def test_board_phase_patch_covers_all_four_columns(setup):
    s = setup
    row = create(s)
    for phase in ("todo", "doing", "review", "done"):
        patched = s.client.patch(
            f"/api/v2/task-groups/{row['id']}/phase",
            headers=s.headers,
            json={"phase": phase},
        )
        assert patched.status_code == 200, patched.text
        assert patched.json()["manualPhase"] == phase

        board = s.client.get("/api/v2/task-groups/board", headers=s.headers)
        card = next(
            card
            for column in board.json()["columns"]
            for card in column["cards"]
            if card["id"] == row["id"]
        )
        assert card["boardColumn"] == phase
