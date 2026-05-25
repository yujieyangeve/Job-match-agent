import logging
import os
import time
import hashlib
import json

import numpy as np
import openai
from dotenv import load_dotenv

from . import job_sources

load_dotenv()

logger = logging.getLogger(__name__)

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
OPENAI_EMBEDDING_MODEL = os.environ.get("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")

_job_embeddings = None
_job_signature = None


def _get_openai_client():
    if not OPENAI_API_KEY:
        logger.error("OPENAI_API_KEY is not set")
        raise RuntimeError("OPENAI_API_KEY is not set, unable to create embeddings.")
    logger.debug(f"Creating OpenAI client with base_url={OPENAI_BASE_URL}")
    return openai.OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_BASE_URL)


def _get_embedding(text: str) -> list:
    logger.info(f"Requesting embedding for text of length {len(text)} using model {OPENAI_EMBEDDING_MODEL}")
    start_time = time.time()
    
    try:
        client = _get_openai_client()
        logger.debug(f"Text preview: {text[:100]}...")
        
        response = client.embeddings.create(model=OPENAI_EMBEDDING_MODEL, input=text)
        
        elapsed = time.time() - start_time
        logger.info(f"Embedding API call completed in {elapsed:.2f}s")
        logger.debug(f"Response: {response}")
        
        # Handle both attribute and dict access for response objects
        data = response.data if hasattr(response, "data") else response["data"]
        first_item = data[0]
        embedding = first_item.embedding if hasattr(first_item, 'embedding') else first_item["embedding"]
        
        logger.debug(f"Embedding vector dimension: {len(embedding)}")
        return embedding
    except Exception as e:
        elapsed = time.time() - start_time
        logger.error(f"Embedding API call failed after {elapsed:.2f}s: {str(e)}")
        raise


def _get_jobs_signature(jobs) -> str:
    payload = json.dumps(jobs, sort_keys=True, ensure_ascii=True)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def _ensure_job_embeddings(jobs):
    global _job_embeddings, _job_signature
    current_signature = _get_jobs_signature(jobs)
    if _job_embeddings is not None and _job_signature == current_signature:
        logger.debug("Job embeddings already cached, skipping initialization")
        return

    logger.info(f"Initializing job embeddings for {len(jobs)} jobs")
    embeddings = []
    
    for idx, job in enumerate(jobs, 1):
        logger.debug(f"Generating embedding {idx}/{len(jobs)} for job: {job['title']}")
        text = job_sources.get_job_text(job)
        embedding = _get_embedding(text)
        embeddings.append(np.array(embedding, dtype=np.float32))

    if not embeddings:
        logger.error("No embeddings generated from job data")
        raise RuntimeError("No job data available to build the vector index.")

    _job_embeddings = np.vstack(embeddings)
    _job_signature = current_signature
    logger.info(f"Job embeddings initialized successfully. Matrix shape: {_job_embeddings.shape}")


def _cosine_similarity(query_vector: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    query_norm = np.linalg.norm(query_vector)
    matrix_norm = np.linalg.norm(matrix, axis=1)
    denom = np.maximum(query_norm * matrix_norm, 1e-8)
    return (matrix @ query_vector) / denom


def match_jobs(
    resume: str,
    project_experience: str = "",
    top_k: int = 3,
    search_query: str = "",
    location: str = "",
):
    logger.info(f"Starting job matching with top_k={top_k}")
    logger.debug(f"Resume length: {len(resume)}, Project experience length: {len(project_experience)}")
    
    candidate_text = "\n\n".join(
        segment.strip() for segment in [resume, project_experience] if segment and segment.strip()
    )
    if not candidate_text:
        logger.warning("No candidate text provided for matching")
        raise ValueError("Please provide resume or project_experience.")

    logger.debug(f"Combined candidate text length: {len(candidate_text)}")
    
    jobs = job_sources.get_jobs(search_query=search_query, location=location, limit=max(top_k, 10))
    if not jobs:
        logger.error("Configured job source returned no jobs")
        raise RuntimeError("No jobs are available from the configured job source.")

    _ensure_job_embeddings(jobs)
    logger.debug(f"Getting embedding for candidate text")
    query_embedding = np.array(_get_embedding(candidate_text), dtype=np.float32)
    
    logger.debug(f"Computing cosine similarity between candidate and {len(jobs)} jobs")
    similarities = _cosine_similarity(query_embedding, _job_embeddings)
    top_indices = np.argsort(similarities)[::-1][:top_k]

    logger.info(f"Top {top_k} matches found")
    results = []
    for rank, idx in enumerate(top_indices, 1):
        job = jobs[int(idx)]
        score = float(similarities[int(idx)])
        logger.debug(f"Rank {rank}: {job['title']} (score: {score:.4f})")
        results.append(
            {
                "id": job["id"],
                "title": job["title"],
                "description": job["description"],
                "skills": job["skills"],
                "company": job.get("company", ""),
                "location": job.get("location", ""),
                "url": job.get("url", ""),
                "source": job.get("source", ""),
                "score": float(round(score, 4)),
            }
        )

    logger.info(f"Job matching completed successfully")
    return results
