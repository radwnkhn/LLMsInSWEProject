# Alibi

Alibi helps lifters review their technique from video. Upload a set to see a rep-by-rep breakdown
and, when the footage supports it, a prioritized form correction, a next-set cue, and an annotated
frame.

The application combines pose estimation, measured movement data, and AI coaching. Generated
feedback is checked against the video's measurements before it reaches the lifter. When the
video does not support a reliable assessment, Alibi explains what could not be measured.

[Open Alibi](https://alibi-formcheck.vercel.app)

## What you can do

- Get illustrated filming guidance for squat, deadlift, bench press, overhead press, Romanian
  deadlift, bicep curl, push-up, and lateral raise. Rep counting and form feedback for bicep curls
  and lateral raises are still being validated.
- Upload an MP4 or MOV video up to 60 seconds and 200 MB. Preview it and optionally choose a
  segment. Results play that segment, and Alibi keeps the full processed video.
- Keep the default **Blur faces** setting to blur detected faces in your upload.
- Follow progress from upload and video preparation through measurement, feedback, and validation.
- Review coaching explanations, measured reps, annotated frames, and a pose skeleton over your video.
- Browse your history and select two sets of the same lift with available measurements. Use
  **Compare selected uploads** at the top of History to review them side by side.
- Rate feedback and delete individual uploads or your account.
- As an admin, review analyses and validation attempts and manage the lift fault catalog.
- As an admin, see LLM token usage and estimated cost per attempt and per analysis, and a cost summary
  for a date range that includes the share spent on correction retries.
- As an admin, see sign-ups and uploads per day, browse uploads by date and lift, and remove an
  off-topic or inappropriate upload with a reason. Removals are logged, and the owner is told a moderator
  removed it.

## Application structure

```mermaid
flowchart LR
    Web["Web app<br/>Next.js / React<br/>frontend/"] <--> API["API and analysis<br/>FastAPI / OpenCV / MediaPipe / NumPy<br/>backend/"]
    API <--> Data["Supabase<br/>Auth / Postgres / Storage<br/>supabase/migrations/"]
    API <--> AI["LLM provider<br/>Claude / Gemini / OpenAI"]
```

The frontend handles the upload and review experience. The backend authenticates requests,
coordinates video analysis, validates AI output, and saves results. Supabase provides accounts,
relational data, and private media storage. LLM credentials are used only by the backend.

```text
frontend/             Next.js pages, shared components, and browser tests
backend/app/          FastAPI routes, pose analysis, measurements, and feedback validation
backend/tests/        Backend unit and integration tests
backend/scripts/      Pose model download and runtime checks
supabase/migrations/  Database schema, access policies, and seed data
docs/                 User stories, acceptance criteria, and TDD evidence
issues/               GitHub issue definitions and creation scripts
render.yaml           Backend deployment configuration
```

## How analysis works

1. The lifter selects an exercise and uploads a video, with an optional segment and face blurring.
2. The server prepares the video. OpenCV reads the selected segment, and MediaPipe estimates
   body landmarks for sampled frames. With blurring enabled, Alibi runs landmark extraction and
   face blurring in parallel on the temporary video, then matches the landmarks to the blurred
   frames by frame number and timestamp.
3. The measurement code calculates reps, joint angles, movement metrics, and camera visibility.
4. The configured LLM receives measurements and selected frames and returns structured feedback.
5. A deterministic validator checks the response's schema, cited reps, faults, and measurements.
6. Invalid feedback goes through a correction loop, with at most three attempts. If it still
   fails validation, the application returns pose-based measurements and the rep breakdown.

Videos with insufficient visibility or usable movement receive an explanation instead of a
coaching result. Completed analyses, their measurements, and validation attempts are saved for
later review.

Squat counting checks standing, descent, bottom, ascent, and return phases using local body-normalized
movement evidence. Tracking gaps or abrupt camera changes can prevent coaching. Measurements remain
estimates; matching the LLM reply to them does not independently verify their accuracy. See the
[segmentation investigation and release checks](docs/video-segmentation-investigation.md).

## Video privacy

**Blur faces** is on by default. Alibi blurs detected faces on the server before saving the video
to private storage or sending frames to the configured AI provider. Annotations use the blurred
footage, and the server deletes the temporary unblurred files after preparing the upload.
Automatic blurring can miss faces.

If blurring or frame matching fails, Alibi stops the upload and shows an error. If a blurred
analysis fails after the video was saved, upload the original again to retry. For unblurred
uploads, **Retry** uses the saved video.

## Run locally

Prerequisites: Python 3.13, Node.js 22, and npm. The Makefile commands below use a Bash-compatible
environment such as Linux, macOS, or WSL. The real-video setup also uses Docker.

Install dependencies:

```bash
make setup
```

To explore the application without external credentials, start the API in test mode:

```bash
make backend-test-mode
```

In another terminal, start the frontend:

```bash
make frontend
```

Open [localhost:3000](http://localhost:3000). The API runs on
[localhost:8000](http://localhost:8000). Test mode uses in-memory data, synthetic poses, and
mocked AI responses.

For real video analysis:

1. Copy [`backend/.env.example`](backend/.env.example) to `backend/.env` and configure Supabase,
   the database connection, and your LLM provider and key. Keep the real file out of Git.
2. Apply the database migrations in [`supabase/migrations/`](supabase/migrations/) with the migration runner,
   which uses `DATABASE_URL` from `backend/.env` and records each applied file in `public.schema_migrations`:

   ```bash
   cd backend && set -a && . ./.env && set +a
   .venv/bin/python -m app.migrations status   # applied and pending files; exits 1 if any are pending
   .venv/bin/python -m app.migrations apply    # runs pending files in order, one transaction each
   ```

   For a database whose migrations were applied by hand before this tracking existed, check its schema and
   then run `baseline` once to record them without running them again. Run `status` after every pull that adds
   a migration. The Alpha signup flow expects email confirmation to be disabled in Supabase Auth.
3. Stop the test-mode API, then build and start the backend with its model and native libraries:

   ```bash
   docker build -t alibi-api backend
   docker run --rm --env-file backend/.env -e PORT=10000 -p 8000:10000 alibi-api
   ```

For native backend development, install the system libraries listed in
[`backend/Dockerfile`](backend/Dockerfile), run `bash backend/scripts/download_pose_model.sh`,
set `POSE_MODEL_PATH=models/pose_landmarker_full.task` in `backend/.env`, and use `make backend`.

The frontend uses `http://localhost:8000` by default. Set `NEXT_PUBLIC_API_URL` in
`frontend/.env.local` if the API is hosted elsewhere, and include the frontend origin in the
backend's `CORS_ORIGINS`.

## Tests and development

```bash
make test                             # Backend and frontend tests with coverage
npm --prefix frontend run e2e          # Playwright browser tests
docker build -t alibi-api backend      # Build the backend runtime image
docker run --rm alibi-api python scripts/check_pose_runtime.py
```

Automated application tests mock the LLM; CI does not call a real provider. Database migration
and access-policy tests require `TEST_DATABASE_URL` pointing to a disposable Postgres database.
The container check runs real pose inference without application credentials.

Before a release, run the local real-video regression from `backend/` with the backend virtual
environment active. It writes a pass/fail report using the private originals and human-reviewed labels.

```bash
python -m tests.real_video_regression
```

See the [fixture instructions](backend/tests/fixtures/labeled_videos/README.md) for label review,
report locations, and the optional live coaching check.

Development follows test-driven development: acceptance criteria map to tests, failing tests
are recorded before implementation, and coverage is reported in CI. See the
[user stories and acceptance criteria](docs/User_Stories_and_Acceptance_Criteria.md) and
[TDD evidence](docs/tdd/README.md) for implementation details.

## Deployment

| Component | Host | Configuration |
| --- | --- | --- |
| Frontend | Vercel | Use `frontend/` as the project root and set `NEXT_PUBLIC_API_URL` to the API URL. |
| Backend | Render | Use [`render.yaml`](render.yaml) and [`backend/Dockerfile`](backend/Dockerfile); set backend environment variables in Render. |
| Accounts, data, and media | Supabase | Run `python -m app.migrations apply` (then `status`) and configure Auth and the private storage bucket. |
| AI feedback | Configured LLM provider | Set `LLM_PROVIDER`, `LLM_API_KEY`, and optionally `LLM_MODEL` on the backend. |
| AI cost estimates | Backend config | Prices per model are in [`backend/app/llm_prices.json`](backend/app/llm_prices.json) (dollars per million tokens). Check them against current provider pricing; point `LLM_PRICES_FILE` at another file to override. |

The backend image includes MediaPipe's native libraries and pose model. A real inference check
runs before the API starts accepting requests. CI also verifies inference in the finished container.

After deploying, check the [production API health endpoint](https://alibi-api-c14u.onrender.com/health)
and the [frontend status page](https://alibi-formcheck.vercel.app/status), then verify an upload
through the complete analysis flow. Configure `CORS_ORIGINS` for the deployed frontend.
