"""
Application Factory
"""

import os
import logging
import sys
from flask import Flask, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from config.config import get_config

# Extensions
db = SQLAlchemy()
migrate = Migrate()
limiter = Limiter(key_func=get_remote_address)


def create_app(config_obj=None):

    app = Flask(__name__)

    cfg = config_obj or get_config()
    app.config.from_object(cfg)

    app.config["SQLALCHEMY_DATABASE_URI"] = cfg.SQLALCHEMY_DATABASE_URI
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    configure_logging(app)

    db.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)

    # CORS
    try:
        from flask_cors import CORS
        CORS(app)
    except ImportError:
        app.logger.warning("flask-cors not installed")

    # Register Blueprints
    from app.routes.resume_routes import resume_bp
    from app.routes.screening_routes import screening_bp
    from app.routes.analytics_routes import analytics_bp

    app.register_blueprint(resume_bp, url_prefix="/api/v1/resumes")
    app.register_blueprint(screening_bp, url_prefix="/api/v1/screening")
    app.register_blueprint(analytics_bp, url_prefix="/api/v1/analytics")

    register_error_handlers(app)

    @app.route("/")
    def home():
        return {"message": "Resume Bias Detection API"}

    @app.route("/health")
    def health():
        return {"status": "healthy"}

    return app


def configure_logging(app):

    log_level = getattr(logging, "INFO")

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(
        "[%(asctime)s] %(levelname)s: %(message)s"
    ))

    app.logger.handlers.clear()
    app.logger.addHandler(handler)
    app.logger.setLevel(log_level)


def register_error_handlers(app):

    from werkzeug.exceptions import HTTPException

    @app.errorhandler(HTTPException)
    def handle_http_error(e):
        return jsonify({
            "error": e.description
        }), e.code

    @app.errorhandler(Exception)
    def handle_exception(e):
        app.logger.error(str(e))
        return jsonify({
            "error": "Internal Server Error"
        }), 500