import logging
from flask import Blueprint, jsonify, request
from . import job_sources

from . import pdf_parser
from .vector_store import match_jobs

logger = logging.getLogger(__name__)

bp = Blueprint('main', __name__)


@bp.route('/health')
def health():
    return jsonify(status='ok')


@bp.route('/')
def hello():
    return jsonify(message='Hello, world!')


@bp.route('/jobs')
def jobs():
    try:
        force_refresh = request.args.get('refresh') == '1'
        search_query = request.args.get('q', '')
        location = request.args.get('location', '')
        limit = request.args.get('limit', type=int)
        return jsonify(
            jobs=job_sources.get_jobs(
                force_refresh=force_refresh,
                search_query=search_query,
                location=location,
                limit=limit,
            )
        )
    except Exception as exc:
        logger.error(f"Job listing fetch failed: {str(exc)}")
        return jsonify(error=str(exc)), 500


@bp.route('/match', methods=['POST'])
def match():
    logger.info(f"Received /match request from {request.remote_addr}")
    
    resume_file = request.files.get('resume_file')
    parsed_resume = None
    project_experience = ''
    resume = ''
    search_query = ''
    location = ''
    limit = 3

    if resume_file:
        logger.info(f"Processing PDF file: {resume_file.filename} ({len(resume_file.read())} bytes)")
        resume_file.seek(0)  # Reset file pointer
        
        try:
            logger.debug("Calling pdf_parser.extract_resume_info_from_pdf")
            parsed_resume = pdf_parser.extract_resume_info_from_pdf(resume_file.stream)
            logger.info(f"Successfully parsed resume from PDF")
        except Exception as exc:
            logger.error(f"PDF parsing failed: {str(exc)}")
            return jsonify(error=str(exc)), 400

        resume = 'Skills: ' + ', '.join(parsed_resume.get('skills', []))
        extracted_experience = parsed_resume.get('project_experience', '')
        project_experience = ' '.join(
            part for part in [extracted_experience, request.form.get('project_experience', '')] if part
        )
        search_query = request.form.get('q', '')
        location = request.form.get('location', '')
        limit = request.form.get('limit', type=int) or 3
        logger.debug(f"Processed resume from PDF: {len(resume)} chars, experience: {len(project_experience)} chars")
    else:
        logger.debug("Processing JSON payload")
        payload = request.get_json(silent=True) or {}
        resume = payload.get('resume', '')
        project_experience = payload.get('project_experience', '')
        search_query = payload.get('q', '')
        location = payload.get('location', '')
        limit = int(payload.get('limit', 3) or 3)
        logger.debug(f"JSON payload - resume: {len(resume)} chars, experience: {len(project_experience)} chars")

    if not resume and not project_experience:
        logger.warning("No resume or project_experience provided")
        return jsonify(error='Please provide resume or project_experience.'), 400

    try:
        logger.info("Calling match_jobs")
        matches = match_jobs(
            resume,
            project_experience,
            top_k=limit,
            search_query=search_query,
            location=location,
        )
        logger.info(f"Successfully found {len(matches)} job matches")
    except Exception as exc:
        logger.error(f"Job matching failed: {str(exc)}")
        return jsonify(error=str(exc)), 500

    response = {"matches": matches}
    if parsed_resume is not None:
        response["parsed_resume"] = parsed_resume

    logger.info(f"Returning successful /match response with {len(matches)} matches")
    return jsonify(response)
