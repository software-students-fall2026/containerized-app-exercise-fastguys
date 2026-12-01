![ML client CI](https://github.com/software-students-fall2026/containerized-app-exercise-fastguys/actions/workflows/machine-learning-client.yml/badge.svg)
![Web app CI](https://github.com/software-students-fall2026/containerized-app-exercise-fastguys/actions/workflows/web-app.yml/badge.svg)
![Lint-free](https://github.com/software-students-fall2026/containerized-app-exercise-fastguys/actions/workflows/lint.yml/badge.svg)

# Blink Test

A blinking speed game. Press Start and blink as fast as you can for 10 seconds. Your webcam watches your eyes, a machine learning model counts every blink, and at the end you find out which animal you are. Every score is saved, and a leaderboard shows the best players and how many of each animal there are.

| Blinks in 10 seconds | Animal   |
| -------------------- | -------- |
| 0 to 9               | Sloth    |
| 10 to 19             | Tortoise |
| 20 to 29             | Cat      |
| 30 to 39             | Rabbit   |
| 40 or more           | Cheetah  |

## Team

- [Daniyal Malik](https://github.com/DaniyalMlk)
- [Jay Yu](https://github.com/Jayyu2005)
- [James Li](https://github.com/DyingRavioli)
- [Pranay Engineer](https://github.com/PranayEng)
- [Danial Sagimbayev](https://github.com/catw1thtea)

## Task board

Our work is tracked on the team's [GitHub Projects task board](https://github.com/software-students-fall2026/containerized-app-exercise-fastguys/projects).

## How it works

The system is three containers that run together.

| Container   | Folder                    | What it does                                                                                           |
| ----------- | ------------------------- | ------------------------------------------------------------------------------------------------------ |
| `web-app`   | `web-app/`                | Flask app with the game pages. Sends a camera frame to the ML client ten times a second during a game. |
| `ml-client` | `machine-learning-client/` | Finds the face in each frame with MediaPipe, measures how open the eyes are, and counts blinks.        |
| `mongodb`   | official `mongo` image    | Stores every game and every frame result.                                                              |

How a blink is detected:

1. MediaPipe's face landmarker finds 478 points on the face. Six of them outline each eye.
2. The eye aspect ratio compares each eye's height to its width. An open eye gives about 0.3, a closed eye is close to 0.
3. When the average ratio of both eyes drops below 0.2, the eyes count as closed.
4. A blink is counted each time the eyes go from open to closed.

If no face is found, the ML client also says why (`no_face`, `too_dark` or `bad_image`), and that frame is never counted as a blink.

## Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and a webcam. Nothing else has to be installed.

1. Get the code:

   ```bash
   git clone https://github.com/software-students-fall2026/containerized-app-exercise-fastguys.git
   cd containerized-app-exercise-fastguys
   ```

2. Create your settings file from the example:

   ```bash
   cp env.example .env
   ```

   On Windows Command Prompt use `copy env.example .env`.

3. Build and start all three containers:

   ```bash
   docker compose up --build
   ```

   The first build takes a few minutes, because it installs MediaPipe and downloads the face model.

4. Open <http://localhost:8000> in a browser, allow camera access, and press Start.

5. To stop, press `Ctrl+C`, then run:

   ```bash
   docker compose down
   ```

   Scores are kept between runs. To delete them too, run `docker compose down -v`.

## Settings

All settings live in the `.env` file, which is not stored in git. [env.example](./env.example) holds working values, so copying it is enough. None of the values is secret: the database has no password and can only be reached from inside Docker.

| Variable         | Example value                         | Used by            | Meaning                                         |
| ---------------- | ------------------------------------- | ------------------ | ----------------------------------------------- |
| `MONGO_URI`      | `mongodb://mongodb:27017`             | web app, ML client | Address of the database container.              |
| `DB_NAME`        | `blink_test`                          | web app, ML client | Name of the database.                           |
| `ML_SERVICE_URL` | `http://ml-client:5001/process_frame` | web app            | Where the web app sends camera frames.          |
| `WEB_PORT`       | `8000`                                | docker compose     | Port on your computer for the web app.          |
| `ML_PORT`        | `5001`                                | docker compose     | Port on your computer for the ML client.        |

The web app uses port 8000 on your computer because macOS already uses port 5000 for AirPlay. If 8000 is taken as well, change `WEB_PORT` in `.env` and open that port instead.

## Database

MongoDB runs from the official `mongo:7` image and is started by `docker compose`. There is no starter data to import. The database and its two collections are created the first time a game is played:

- `games`: one record per game, with its blink count, status and animal.
- `frame_results`: one record per camera frame, with whether a face was found, whether the eyes were open and the eye aspect ratio.

## Development

Each subsystem has its own `Pipfile`. You need Python 3.12 and [pipenv](https://pipenv.pypa.io).

### ML client

```bash
cd machine-learning-client
pipenv install --dev
pipenv run python face_model.py           # downloads the face model once
pipenv run python -m pytest --cov=.       # tests with coverage
pipenv run python detector.py photo.jpg   # try the detector on a photo
```

### Web app

```bash
cd web-app
pipenv install --dev
pipenv run coverage run -m pytest         # run the tests
pipenv run coverage report                # show coverage
```

### Formatting and linting

Run these inside either folder before opening a pull request:

```bash
pipenv run black .
pipenv run pylint **/*.py
```
