import io
import json
import logging
import os
import time
from typing import IO, Dict, Union

import openai
from dotenv import load_dotenv
from PyPDF2 import PdfReader

load_dotenv()

logger = logging.getLogger(__name__)

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
OPENAI_PARSING_MODEL = os.environ.get("OPENAI_PARSING_MODEL", "gpt-3.5-turbo")


def extract_text_from_pdf(file_stream: IO[bytes]) -> str:
    logger.info("Starting PDF text extraction")
    start_time = time.time()
    try:
        file_stream.seek(0)
        reader = PdfReader(file_stream)
        pages = []
        logger.debug(f"PDF has {len(reader.pages)} pages")
        
        for page_idx, page in enumerate(reader.pages, 1):
            page_text = page.extract_text() or ""
            pages.append(page_text)
            logger.debug(f"Extracted {len(page_text)} characters from page {page_idx}")
        
        extracted_text = "\n\n".join(pages).strip()
        elapsed = time.time() - start_time
        logger.info(f"PDF text extraction completed in {elapsed:.2f}s. Total characters: {len(extracted_text)}")
        return extracted_text
    except Exception as e:
        elapsed = time.time() - start_time
        logger.error(f"PDF extraction failed after {elapsed:.2f}s: {str(e)}")
        raise


def extract_resume_info_from_pdf(file_stream: IO[bytes]) -> Dict[str, Union[list, str]]:
    logger.info("Starting resume extraction from PDF")
    text = extract_text_from_pdf(file_stream)
    
    if not text:
        logger.warning("PDF text extraction resulted in empty text")
        raise ValueError("Uploaded PDF is empty or could not be read.")

    if not OPENAI_API_KEY:
        logger.error("OPENAI_API_KEY is not set")
        raise RuntimeError("OPENAI_API_KEY is not set, unable to parse resume.")

    logger.info(f"Creating OpenAI client for resume parsing with base_url={OPENAI_BASE_URL}")
    client = openai.OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_BASE_URL)
    
    system_prompt = (
        "You are an assistant that extracts resume information. "
        "Return only valid JSON with keys 'skills' (an array of strings) and 'project_experience' (a string summary)."
    )
    user_prompt = (
        "Extract the candidate's skills and project experience from the resume text below. "
        "Do not add any extra commentary. Return exactly one JSON object."
        f"\n\nResume text:\n{text}"
    )

    logger.info(f"Calling ChatCompletion API with model={OPENAI_PARSING_MODEL}, text_length={len(text)}")
    start_time = time.time()
    
    try:
        response = client.chat.completions.create(
            model=OPENAI_PARSING_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )
        
        elapsed = time.time() - start_time
        logger.info(f"ChatCompletion API call completed in {elapsed:.2f}s")
        logger.debug(f"API Response: {response}")
        
        choice = response.choices[0]
        content = choice.message.content
        
        if not content:
            logger.error("ChatCompletion API returned empty content")
            raise ValueError("Unable to extract resume information from OpenAI response.")
        
        logger.debug(f"Extracted content (first 200 chars): {content[:200]}...")

        try:
            parsed = json.loads(content)
            logger.debug("Successfully parsed JSON response")
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {str(e)}")
            raise ValueError("Unable to parse resume extraction response as JSON.")
        
        skills = parsed.get("skills") or []
        project_experience = parsed.get("project_experience", "")
        
        if isinstance(skills, str):
            skills = [skills]
        
        logger.info(f"Resume parsing completed. Extracted {len(skills)} skills and project experience summary")
        logger.debug(f"Skills: {skills}")
        logger.debug(f"Project experience (first 200 chars): {project_experience[:200]}...")
        
        return {
            "skills": skills,
            "project_experience": project_experience,
        }
    except Exception as e:
        elapsed = time.time() - start_time
        logger.error(f"Resume parsing failed after {elapsed:.2f}s: {str(e)}")
        raise
