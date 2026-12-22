# Craft Connect

Craft Connect is a web app for documenting traditional crafts. People sign up with their phone number, upload photos and videos of a craft, and browse what others have shared. It was developed in collaboration with [Swecha](https://swecha.org/), and all content is stored in the Swecha Corpus.

**Live app:** [craft-connect.streamlit.app](https://craft-connect.streamlit.app/)

## Features

- Sign up with a phone OTP, sign in with phone number and password
- Upload images and videos up to 1 GB, sent in small parts
- Choose a category, language and usage rights for each craft
- Browse photos and videos in the community gallery, filtered by category (sign-in required)

## How it works

```
Streamlit frontend  ──▶  FastAPI backend  ──▶  Swecha Corpus API
    port 8501               port 8000           api.corpus.swecha.org
```

The frontend never talks to the Corpus API directly. The backend handles its authentication, chunked uploads and error responses.

```
craft-connect/
├── backend/
│   ├── main.py                     # API routes
│   ├── services/corpus_service.py  # Swecha Corpus API client
│   ├── tests/
│   └── start.sh / start.bat        # Start scripts
├── frontend/
│   ├── home.py                     # Entry point
│   ├── pages/                      # Share Craft, Community Gallery
│   ├── utils.py                    # Shared helpers
│   └── tests/
├── pyproject.toml                  # Ruff settings
└── requirements-dev.txt            # Everything needed for development
```

## Run it locally

You need Python 3.10 or newer.

```bash
git clone https://github.com/Umarfaaruk/craft-connect.git
cd craft-connect
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r backend/requirements.txt -r frontend/requirements.txt
```

Start the backend:

```bash
./backend/start.sh                # Windows: backend\start.bat
```

In a second terminal, with the virtual environment active, start the frontend:

```bash
cd frontend
streamlit run home.py
```

The app opens at http://localhost:8501. The API docs are at http://localhost:8000/docs.

## Configuration

Every setting is optional for local development.

| Variable | Where | Default |
|----------|-------|---------|
| `BACKEND_URL` | `frontend/.streamlit/secrets.toml` or environment | `http://127.0.0.1:8000` |
| `SWECHA_API_BASE_URL` | `backend/.env` | `https://api.corpus.swecha.org` |
| `SWECHA_CATEGORIES_URL` | `backend/.env` | `<base URL>/api/v1/categories/` |
| `CORS_ORIGINS` | `backend/.env` | none (comma-separated list) |

Copy `backend/.env.example` and `frontend/.streamlit/secrets.toml.example` to get started.

## Deployment

The two parts are deployed separately:

1. **Backend:** a Render web service with root directory `backend`, started with `uvicorn main:app --host 0.0.0.0 --port $PORT`. Auto-deploy is off, so deploy it by hand after merging backend changes.
2. **Frontend:** on Streamlit Community Cloud, set the main file to `frontend/home.py` and add `BACKEND_URL` with the backend's public URL under **Settings > Secrets**.

## API

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Check that the server is running |
| `POST` | `/token` | Sign in |
| `POST` | `/auth/signup/send-otp` | Send a signup OTP |
| `POST` | `/auth/signup/verify-otp` | Verify the OTP and create the account |
| `GET` | `/categories` | List categories |
| `GET` | `/languages` | List languages |
| `GET` | `/crafts` | List crafts, with filters and paging |
| `GET` | `/crafts/{id}/media-url` | Get a temporary link to the image or video |
| `POST` | `/crafts` | Upload a craft |

Everything except `/health` and the sign-in and sign-up routes needs a bearer token. The Corpus API has its own docs at [api.corpus.swecha.org/docs](https://api.corpus.swecha.org/docs).

## Development

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
(cd backend && python -m pytest)
(cd frontend && python -m pytest)
```

The tests use fakes, so they never contact the Corpus API. GitHub Actions runs the same checks on every pull request.
