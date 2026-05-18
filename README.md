# Hospital Bulk Processing API

A FastAPI service that accepts CSV uploads of hospital records, creates them concurrently via the [Hospital Directory API](https://hospital-directory.onrender.com/docs), and activates them as a batch on success.

## Features

- **Bulk creation** — upload a CSV (up to 20 rows); hospitals are created in parallel with a shared batch ID
- **Batch activation** — calls `PATCH /hospitals/batch/{id}/activate` once all hospitals are created successfully
- **Real-time progress** — poll `GET /hospitals/bulk/{batch_id}/status` or subscribe via WebSocket for live updates
- **CSV pre-validation** — `POST /hospitals/bulk/validate` checks your file before processing
- **Resume failed batches** — `POST /hospitals/bulk/{batch_id}/resume` retries only the failed hospitals
- **Retry with exponential backoff** — transient 5xx/429 errors from the upstream API are retried automatically
- **Comprehensive edge-case handling** — wrong file type, encoding errors, missing columns, invalid phone formats, partial failures

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/hospitals/bulk` | Upload CSV and start bulk processing |
| `GET` | `/api/v1/hospitals/bulk/{batch_id}/status` | Poll processing status |
| `POST` | `/api/v1/hospitals/bulk/validate` | Validate CSV without processing |
| `POST` | `/api/v1/hospitals/bulk/{batch_id}/resume` | Resume failed hospitals |
| `WS` | `/api/v1/hospitals/bulk/{batch_id}/ws` | WebSocket progress stream |
| `GET` | `/health` | Health check |

Full interactive docs available at `/docs` (Swagger UI) and `/redoc`.

## CSV Format

```csv
name,address,phone
Manipal Hospital,123 Kormangla,1800-1234
Civil Hospital,456 HSR,1800-9876
```

- `name` — required
- `address` — required
- `phone` — optional; if present must contain at least 7 digits and use standard phone characters

Maximum 20 rows per upload.

## Quick Start

### Local (with Python venv)

```bash
# Create and activate virtual environment
python3.12 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy and edit environment variables
cp .env.example .env

# Start the server
uvicorn app.main:app --reload --port 8000
```

Visit [http://localhost:8000/docs](http://localhost:8000/docs) for the Swagger UI.

### Docker

```bash
# Build and start
docker-compose up --build

# Verify
curl http://localhost:8000/health
```

### Run Tests

```bash
pytest tests/ -v
```

## Configuration

All settings are read from environment variables (or `.env`):

| Variable | Default | Description |
|----------|---------|-------------|
| `HOSPITAL_API_BASE_URL` | `https://hospital-directory.onrender.com` | Upstream API base URL |
| `MAX_CSV_ROWS` | `20` | Maximum hospitals per upload |
| `MAX_CONCURRENT_REQUESTS` | `5` | Parallel HTTP calls to upstream API |
| `REQUEST_TIMEOUT_SECONDS` | `30` | Per-request timeout |
| `RETRY_MAX_ATTEMPTS` | `3` | Retries for 5xx/429 responses |
| `RETRY_BASE_DELAY_SECONDS` | `1.0` | Base delay for exponential backoff |


## Architecture

```
POST /hospitals/bulk
  └─ parse_csv()          ← validate file, decode, parse rows
  └─ uuid.uuid4()         ← generate batch_id
  └─ BackgroundTask        ← return 202 immediately
       └─ process_bulk()
            └─ asyncio.gather() + Semaphore(5)
                 └─ HospitalAPIClient.create_hospital() × N  (with retry)
            └─ HospitalAPIClient.activate_batch()   (only if 0 failures)
            └─ BatchStore.finalize()

GET /hospitals/bulk/{batch_id}/status
  └─ BatchStore.get()     ← read current state
```

## Project Structure

```
app/
  main.py                 FastAPI app + exception handler
  api/v1/hospitals.py     Route handlers
  core/config.py          pydantic-settings configuration
  models/schemas.py       Pydantic request/response models
  services/
    csv_parser.py         CSV validation and parsing
    external_api.py       Async httpx client with retry logic
    hospital_service.py   Bulk orchestration
  storage/memory_store.py asyncio-safe in-memory state
  utils/validators.py     Phone number validation
tests/
  unit/                   Isolated unit tests per module
  integration/            End-to-end tests via httpx ASGI transport
```
