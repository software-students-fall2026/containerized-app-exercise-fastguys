"""Unit tests for the Blink Speed Test web app."""

from unittest.mock import MagicMock, patch
import mongomock
import pytest
import requests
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


def ml_reply(blink_count):
    """Return a stand-in for the ML client's answer to one frame."""
    reply = MagicMock()
    reply.json.return_value = {"blink_count": blink_count}
    reply.raise_for_status.return_value = None
    return reply


def test_start_game_creates_a_game_and_shows_the_game_page(client):
    """Starting a game saves a new record and opens the camera page for it."""
    res = client.get("/api/game/start")

    assert res.status_code == 200
    game = app_module.db.games.find_one()
    assert game["status"] == "in_progress"
    assert game["blink_count"] == 0
    assert game["game_id"] in res.get_data(as_text=True)


def test_each_start_creates_a_different_game(client):
    """Two players never share a game id."""
    client.get("/api/game/start")
    client.get("/api/game/start")

    game_ids = [game["game_id"] for game in app_module.db.games.find()]
    assert len(set(game_ids)) == 2


@patch("app.requests.post")
def test_game_flow(mock_post, client):
    """Test starting, sending a frame, finishing, and fetching the leaderboard."""
    mock_post.return_value = ml_reply(25)

    start_res = client.get("/api/game/start")
    assert start_res.status_code == 200
    game_id = app_module.db.games.find_one()["game_id"]

    frame_res = client.post(
        f"/api/game/{game_id}/frame", json={"image": "base64_sample"}
    )
    assert frame_res.status_code == 200
    assert frame_res.get_json() == {"game_id": game_id, "blink_count": 25}

    finish_res = client.get(f"/api/game/{game_id}/finish")
    assert finish_res.status_code == 200
    assert "You are a Cat!" in finish_res.get_data(as_text=True)

    saved = app_module.db.games.find_one({"game_id": game_id})
    assert saved["status"] == "completed"
    assert saved["animal"] == "Cat"
    assert saved["blink_count"] == 25

    board_res = client.get("/api/leaderboard")
    assert board_res.status_code == 200
    assert game_id in board_res.get_data(as_text=True)


@patch("app.requests.post")
def test_frame_is_forwarded_to_the_ml_client(mock_post, client):
    """The frame goes to the ML client's address together with the game id."""
    mock_post.return_value = ml_reply(3)

    client.post("/api/game/abc/frame", json={"image": "base64_sample"})

    address = mock_post.call_args.args[0]
    sent = mock_post.call_args.kwargs["json"]
    assert address == "http://ml-test:5001/process_frame"
    assert sent == {"game_id": "abc", "image": "base64_sample"}


@patch("app.requests.post")
def test_ml_client_failure_gives_502(mock_post, client):
    """If the ML client cannot be reached the page gets an error, not a crash."""
    mock_post.side_effect = requests.ConnectionError("ml client is down")

    res = client.post("/api/game/abc/frame", json={"image": "base64_sample"})

    assert res.status_code == 502
    assert "ml client is down" in res.get_json()["error"]


@patch("app.requests.post")
def test_ml_client_error_status_gives_502(mock_post, client):
    """An error answer from the ML client is reported as 502 too."""
    reply = MagicMock()
    reply.raise_for_status.side_effect = requests.HTTPError("503 from ml client")
    mock_post.return_value = reply

    res = client.post("/api/game/abc/frame", json={"image": "base64_sample"})

    assert res.status_code == 502


def test_bad_requests(client):
    """Test missing image and unknown game ID error responses."""
    assert client.post("/api/game/123/frame", json={}).status_code == 400
    assert client.post("/api/game/123/frame", data="not json").status_code == 400
    assert client.get("/api/game/123/finish").status_code == 404


def test_empty_leaderboard_loads(client):
    """The leaderboard page works before anyone has played."""
    res = client.get("/api/leaderboard")

    assert res.status_code == 200
    assert "Cheetah: 0" in res.get_data(as_text=True)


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
