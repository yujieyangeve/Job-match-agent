import logging
from flask import Flask

from .logging_config import setup_logging


def create_app():
    app = Flask(__name__)
    
    # Configure logging
    setup_logging(app)
    
    logger = logging.getLogger(__name__)
    logger.info("Creating Flask application")

    from .routes import bp
    app.register_blueprint(bp)
    
    logger.info("Flask application created successfully")
    return app
