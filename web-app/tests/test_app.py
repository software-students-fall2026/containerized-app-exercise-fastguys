"""Unit tests for the Blink Speed Test web app."""

from unittest.mock import MagicMock, patch
import mongomock
import pytest
import app as app_module


@pytest.fixture(name="client")
def fixture_client(monkeypatch):
    """Provide a Flask test client with a mocked database and ML URL."""
    mock_db = mongomock.MongoClient().blink_test
    monkeypatch.setattr(app_module, "db", mock_db)
    monkeypatch.setattr(
        app_module, "ML_SERVICE_URL", "http://ml-test:5001/process_frame"
    )
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as test_client:
        yield test_client


@pytest.mark.parametrize(
    "blinks,expected",
    [
        (0, "Sloth"),
        (9, "Sloth"),
        (10, "Tortoise"),
        (19, "Tortoise"),
        (20, "Cat"),
        (29, "Cat"),
        (30, "Rabbit"),
        (39, "Rabbit"),
        (40, "Cheetah"),
        (55, "Cheetah"),
    ],
)
def test_get_animal(blinks, expected):
    """Test blink counts map to the right animal."""
    assert app_module.get_animal(blinks) == expected


def test_home_page(client):
    """Test the index route loads."""
    res = client.get("/")
    assert res.status_code == 200


@patch("app.requests.post")
def test_game_flow(mock_post, client):
    """Test starting, sending a frame, finishing, and fetching the leaderboard."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"blink_count": 25}
    mock_resp.raise_for_status.return_value = None
    mock_post.return_value = mock_resp

    start_res = client.post("/api/game/start")
    assert start_res.status_code == 201
    game_id = start_res.get_json()["game_id"]

    frame_res = client.post(
        f"/api/game/{game_id}/frame", json={"image": "base64_sample"}
    )
    assert frame_res.status_code == 200
    assert frame_res.get_json()["blink_count"] == 25

    finish_res = client.post(f"/api/game/{game_id}/finish")
    assert finish_res.status_code == 200
    assert finish_res.get_json()["animal"] == "Cat"

    board_res = client.get("/api/leaderboard")
    assert board_res.status_code == 200
    assert len(board_res.get_json()) == 1


def test_bad_requests(client):
    """Test missing image and unknown game ID error responses."""
    assert client.post("/api/game/123/frame", json={}).status_code == 400
    assert client.post("/api/game/123/finish").status_code == 404


def test_leaderboard_counts_all_completed_games(client):
    """Animal counts cover every completed game, not only the top ten."""
    games = app_module.db.games
    games.insert_many(
        [
            {
                "game_id": f"round-{i}",
                "status": "completed",
                "animal": "Cat",
                "blink_count": 20,
            }
            for i in range(10)
        ]
    )
    games.insert_one(
        {
            "game_id": "last-place",
            "status": "completed",
            "animal": "Sloth",
            "blink_count": 2,
        }
    )
    games.insert_one({"game_id": "unfinished", "status": "in_progress"})

    page = client.get("/api/leaderboard").get_data(as_text=True)

    assert "Cat: 10" in page
    assert "Sloth: 1" in page
    assert "Cheetah: 0" in page
    assert "last-place" not in page


@pytest.mark.parametrize(
    "other_scores, expected_rank, listed",
    [([], 1, True), ([35, 27], 2, True), ([40] * 10, 11, False)],
    ids=["first-place", "tied-second", "outside-top-ten"],
)
def test_result_rank(client, other_scores, expected_rank, listed):
    """Rank completed games and highlight the selected entry when it is listed."""
    games = app_module.db.games
    for index, score in enumerate(other_scores):
        games.insert_one(
            {
                "game_id": f"other-{index}",
                "status": "completed",
                "blink_count": score,
                "animal": app_module.get_animal(score),
            }
        )

    for game_id, score in [("mine", 27), ("unfinished", 50)]:
        games.insert_one(
            {"game_id": game_id, "status": "in_progress", "blink_count": score}
        )

    result = client.get("/api/game/mine/finish")
    assert result.status_code == 200
    assert f"27 blinks · Rank #{expected_rank}</h2>" in result.get_data(as_text=True)
    assert b'name="game_id" value="mine"' in result.data

    board = client.get("/api/leaderboard?game_id=mine")
    assert board.status_code == 200
    assert board.data.count(b'class="current-game"') == int(listed)
    assert board.data.count(b"Your game") == int(listed)
    if expected_rank == 2:
        assert b"other-1" in board.data
    assert b"Your game" not in client.get("/api/leaderboard").data
