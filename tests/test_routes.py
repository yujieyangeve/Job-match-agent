import io
import os
import tempfile

from app import create_app
from app import job_sources
from app import pdf_parser
from app import vector_store


def test_health():
    app = create_app()
    client = app.test_client()

    r = client.get('/health')
    assert r.status_code == 200
    assert r.get_json() == {'status': 'ok'}


def test_jobs_list():
    job_sources.clear_cache()
    app = create_app()
    client = app.test_client()

    r = client.get('/jobs')
    assert r.status_code == 200

    payload = r.get_json()
    assert 'jobs' in payload
    assert isinstance(payload['jobs'], list)
    assert any('Backend' in job['title'] for job in payload['jobs'])


def test_match_route(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    monkeypatch.setattr(
        job_sources,
        'get_jobs',
        lambda force_refresh=False, search_query='', location='', limit=None: [
            {
                'id': 'backend-1',
                'title': 'Backend Engineer',
                'description': 'Design backend APIs and services.',
                'skills': ['Python', 'Flask'],
                'company': 'Example Co',
                'location': 'Remote',
                'url': 'https://example.com/backend',
                'source': 'test',
            },
            {
                'id': 'frontend-1',
                'title': 'Frontend Engineer',
                'description': 'Build frontend applications.',
                'skills': ['React'],
                'company': 'Example Co',
                'location': 'Remote',
                'url': 'https://example.com/frontend',
                'source': 'test',
            },
            {
                'id': 'data-1',
                'title': 'Data Engineer',
                'description': 'Build data pipelines.',
                'skills': ['SQL'],
                'company': 'Example Co',
                'location': 'Remote',
                'url': 'https://example.com/data',
                'source': 'test',
            },
        ],
    )
    vector_store._job_embeddings = None
    vector_store._job_signature = None

    def fake_embedding_create(model, input):
        text = input[0] if isinstance(input, list) else input
        lower_text = text.lower()
        if 'fullstack' in lower_text:
            emb = [0.0, 0.0, 0.1]
        elif 'backend' in lower_text:
            emb = [1.0, 0.0, 0.0]
        elif 'frontend' in lower_text:
            emb = [0.0, 1.0, 0.0]
        elif 'data' in lower_text:
            emb = [0.0, 0.0, 1.0]
        else:
            emb = [0.1, 0.1, 0.1]
        return {'data': [{'embedding': emb}]}

    class FakeClient:
        class embeddings:
            @staticmethod
            def create(model, input):
                return fake_embedding_create(model, input)

    monkeypatch.setattr(vector_store, '_get_openai_client', lambda: FakeClient())

    app = create_app()
    client = app.test_client()

    r = client.post('/match', json={'resume': 'Experienced in backend development', 'project_experience': 'Built backend API services'})
    assert r.status_code == 200

    payload = r.get_json()
    assert 'matches' in payload
    assert len(payload['matches']) == 3
    assert payload['matches'][0]['title'].startswith('Backend')
    assert payload['matches'][0]['source'] == 'test'


def test_jobs_list_with_query_params(monkeypatch):
    monkeypatch.setattr(
        job_sources,
        'get_jobs',
        lambda force_refresh=False, search_query='', location='', limit=None: [
            {
                'id': '1',
                'title': f'{search_query or "Any"} Engineer',
                'description': 'Example role',
                'skills': [],
                'company': 'Example Co',
                'location': location or 'Remote',
                'url': '',
                'source': 'test',
            }
        ],
    )

    app = create_app()
    client = app.test_client()

    r = client.get('/jobs?q=python%20developer&location=Sydney&limit=1')
    assert r.status_code == 200
    payload = r.get_json()
    assert payload['jobs'][0]['title'] == 'python developer Engineer'
    assert payload['jobs'][0]['location'] == 'Sydney'


def test_job_results_are_cached_to_local_file(monkeypatch):
    with tempfile.TemporaryDirectory() as tmpdir:
        cache_file = os.path.join(tmpdir, 'job_cache.json')
        job_sources.JOB_SOURCE_CACHE_FILE = cache_file
        job_sources.clear_cache()

        calls = {'count': 0}

        def fake_load_jobs(search_query, location, limit):
            calls['count'] += 1
            return [
                {
                    'id': 'cached-1',
                    'title': 'Cached Backend Engineer',
                    'description': 'Persisted role',
                    'skills': ['Python'],
                    'company': 'Example Co',
                    'location': location or 'Remote',
                    'url': 'https://example.com/cached',
                    'source': 'test',
                }
            ]

        monkeypatch.setattr(job_sources, '_load_jobs', fake_load_jobs)

        jobs = job_sources.get_jobs(search_query='backend', location='Melbourne', limit=1, force_refresh=True)
        assert calls['count'] == 1
        assert os.path.exists(cache_file)
        assert jobs[0]['title'] == 'Cached Backend Engineer'

        job_sources.clear_cache()
        cached_jobs = job_sources.get_jobs(search_query='backend', location='Melbourne', limit=1)
        assert calls['count'] == 1
        assert cached_jobs[0]['title'] == 'Cached Backend Engineer'


def test_match_route_pdf(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    monkeypatch.setattr(
        job_sources,
        'get_jobs',
        lambda force_refresh=False, search_query='', location='', limit=None: [
            {
                'id': 'backend-1',
                'title': 'Backend Engineer',
                'description': 'Design backend APIs and services.',
                'skills': ['Python', 'Flask'],
                'company': 'Example Co',
                'location': 'Remote',
                'url': 'https://example.com/backend',
                'source': 'test',
            },
            {
                'id': 'frontend-1',
                'title': 'Frontend Engineer',
                'description': 'Build frontend applications.',
                'skills': ['React'],
                'company': 'Example Co',
                'location': 'Remote',
                'url': 'https://example.com/frontend',
                'source': 'test',
            },
            {
                'id': 'data-1',
                'title': 'Data Engineer',
                'description': 'Build data pipelines.',
                'skills': ['SQL'],
                'company': 'Example Co',
                'location': 'Remote',
                'url': 'https://example.com/data',
                'source': 'test',
            },
        ],
    )
    vector_store._job_embeddings = None
    vector_store._job_signature = None

    def fake_resume_info(file_stream):
        return {
            'skills': ['Python', 'Flask', 'REST API'],
            'project_experience': 'Built backend API services for a customer-facing application.'
        }

    def fake_embedding_create(model, input):
        text = input[0] if isinstance(input, list) else input
        lower_text = text.lower()
        if 'backend' in lower_text:
            emb = [1.0, 0.0, 0.0]
        elif 'frontend' in lower_text:
            emb = [0.0, 1.0, 0.0]
        elif 'data' in lower_text:
            emb = [0.0, 0.0, 1.0]
        else:
            emb = [0.1, 0.1, 0.1]
        return {'data': [{'embedding': emb}]}

    class FakeClient:
        class embeddings:
            @staticmethod
            def create(model, input):
                return fake_embedding_create(model, input)

    monkeypatch.setattr(pdf_parser, 'extract_resume_info_from_pdf', fake_resume_info)
    monkeypatch.setattr(vector_store, '_get_openai_client', lambda: FakeClient())

    app = create_app()
    client = app.test_client()

    sample_pdf = io.BytesIO(b'%PDF-1.4\n%EOF')
    sample_pdf.seek(0)

    r = client.post(
        '/match',
        data={'resume_file': (sample_pdf, 'resume.pdf', 'application/pdf')},
    )

    assert r.status_code == 200
    payload = r.get_json()
    assert 'matches' in payload
    assert 'parsed_resume' in payload
    assert payload['parsed_resume']['skills'] == ['Python', 'Flask', 'REST API']
    assert payload['matches'][0]['title'].startswith('Backend')
