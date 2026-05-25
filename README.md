Job Match Agent

Quick start:

1. Create and activate a virtual environment:

```bash
python -m venv venv
source venv/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Configure environment variables:

Copy the `.env.example` file to `.env` and update with your OpenAI API key:

```bash
cp .env.example .env
```

Edit `.env` and add your OpenAI API key:

```
OPENAI_API_KEY=your_actual_api_key
OPENAI_BASE_URL=https://aihubmix.com/v1
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
OPENAI_PARSING_MODEL=gpt-3.5-turbo
```

4. Run the app:

```bash
python run.py
```

5. Run tests:

```bash
pytest -q
```


## Job Matching RAG API

This project adds a simple IT job matching service using OpenAI Embeddings for vector retrieval.

### Available endpoints

- `GET /jobs`
  - Returns job postings from the configured source.
  - Add `?refresh=1` to bypass the cache and reload from the upstream source.

- `POST /match`
  - Supports JSON for direct resume text:

```json
{
  "resume": "Candidate resume text",
  "project_experience": "Project experience text"
}
```

  - Also supports PDF resume upload with multipart form-data:

```
resume_file: <resume.pdf>
project_experience: Optional project experience text
```

  - Returns `matches`, including the top 3 most relevant jobs with similarity scores. When uploading a PDF, it also returns `parsed_resume` with extracted `skills` and `project_experience`.

### Job sources

The app supports these job sources:

- `static`: built-in sample jobs for local development.
- `greenhouse`: live public jobs from a Greenhouse board.
- `lever`: live public jobs from a Lever company page.
- `serpapi_google_jobs`: search-backed live jobs from Google Jobs via SerpApi.
- `json_url`: a custom JSON feed you host or proxy from an approved upstream provider.

Every live fetch is also persisted to a local JSON cache file. `/match` uses the same persisted cache path, so once you have fetched jobs, later match requests can retrieve from that local file instead of going back upstream immediately.

Examples:

```env
JOB_SOURCE=greenhouse
GREENHOUSE_BOARD_TOKEN=openai
```

```env
JOB_SOURCE=lever
LEVER_COMPANY=netflix
```

```env
JOB_SOURCE=serpapi_google_jobs
SERPAPI_API_KEY=your_serpapi_key
JOB_SEARCH_QUERY=python developer
JOB_SEARCH_LOCATION=Sydney
JOB_SEARCH_LIMIT=20
```

```env
JOB_SOURCE=json_url
JOB_SOURCE_URL=https://your-domain.example/jobs.json
```

`json_url` accepts either:

```json
[
  {
    "id": "job-1",
    "title": "Backend Engineer",
    "description": "Build APIs",
    "skills": ["Python", "Flask"],
    "company": "Acme",
    "location": "Remote",
    "url": "https://example.com/jobs/1"
  }
]
```

or:

```json
{
  "jobs": [
    {
      "id": "job-1",
      "title": "Backend Engineer",
      "description": "Build APIs"
    }
  ]
}
```

### Environment variables

All environment variables are configured via the `.env` file:

- `OPENAI_API_KEY`: **required** — Your OpenAI API key.
- `OPENAI_BASE_URL`: optional, defaults to `https://api.openai.com/v1`. Set to `https://aihubmix.com/v1` to use AIHubMix or another compatible endpoint.
- `OPENAI_EMBEDDING_MODEL`: optional, defaults to `text-embedding-3-small`.
- `OPENAI_PARSING_MODEL`: optional, defaults to `gpt-3.5-turbo` for resume parsing.
- `LOG_LEVEL`: optional, defaults to `INFO`. Set to `DEBUG` for verbose logging or `WARNING` for less output.
- `JOB_SOURCE`: optional, defaults to `static`. Supported values: `static`, `greenhouse`, `lever`, `json_url`.
- `SERPAPI_API_KEY`: required when `JOB_SOURCE=serpapi_google_jobs`.
- `JOB_SEARCH_QUERY`: optional default query for `/jobs` and `/match` when no request-level `q` is provided.
- `JOB_SEARCH_LOCATION`: optional default location for `/jobs` and `/match`.
- `JOB_SEARCH_LIMIT`: optional default upstream fetch limit.
- `JOB_SOURCE_TIMEOUT_SEC`: optional, defaults to `10`.
- `JOB_SOURCE_CACHE_TTL_SEC`: optional, defaults to `900`.
- `JOB_SOURCE_CACHE_FILE`: optional, defaults to `data/job_search_cache.json`.
- `JOB_SOURCE_URL`: required when `JOB_SOURCE=json_url`.
- `GREENHOUSE_BOARD_TOKEN`: required when `JOB_SOURCE=greenhouse`.
- `LEVER_COMPANY`: required when `JOB_SOURCE=lever`.

### Request-level search filters

You can scope the live job corpus per request:

- `GET /jobs?q=python+developer&location=Sydney&limit=10`
- `POST /match` JSON:

```json
{
  "resume": "Candidate resume text",
  "project_experience": "Built backend APIs",
  "q": "python developer",
  "location": "Sydney",
  "limit": 5
}
```

### Local cache behavior

- The first `/jobs` or `/match` request fetches from the configured upstream source and writes the normalized results to `JOB_SOURCE_CACHE_FILE`.
- Later `/match` requests reuse that local file while the cache entry is still within `JOB_SOURCE_CACHE_TTL_SEC`.
- Add `refresh=1` on `/jobs`, or change the query/location/limit, to force a fresh upstream fetch and overwrite that cache entry.

### Logging

The application includes comprehensive logging for all OpenAI API calls and operations:

- **Console Output**: Logs are printed to stdout with timestamps and level indicators
- **File Output**: Logs are written to `logs/flask_api.log` with rotation (10MB per file, up to 10 backups)
- **Log Levels**: Configure via `LOG_LEVEL` environment variable (`DEBUG`, `INFO`, `WARNING`, `ERROR`)

Log files include:
- API call details (model, input size, execution time)
- API request/response information
- PDF extraction stages
- Job matching process
- Error details with stack traces

To increase verbosity, set in `.env`:
```
LOG_LEVEL=DEBUG
```
