import atexit
import logging

from dotenv import load_dotenv
from flask import Flask, jsonify

from app.config import build_database_url, get_log_level
from app.db import DatabaseError, PostgresTransferRepository, TransferRepository
from app.routes import api


def create_app(repository: TransferRepository | None = None) -> Flask:
    load_dotenv()

    logging.basicConfig(
        level=get_log_level(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    app = Flask(__name__)

    if repository is not None:
        app.extensions["repo"] = repository
    else:
        repo = PostgresTransferRepository(build_database_url())
        app.extensions["repo"] = repo
        atexit.register(repo.close)

    app.register_blueprint(api)

    @app.errorhandler(404)
    def not_found(_exc):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(_exc):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(DatabaseError)
    def database_error(_exc):
        app.logger.exception("Unhandled database error")
        return jsonify({"error": "Database unavailable"}), 503

    return app
