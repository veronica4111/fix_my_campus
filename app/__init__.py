import os

from flask import Flask

from .repository import get_repository
from .routes import bp


def create_app() -> Flask:
    app = Flask(__name__)

    # SECRET_KEY signs the admin session cookie. Set it in the environment;
    # the random fallback only keeps local runs working (sessions reset on restart).
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or os.urandom(32)
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB upload cap

    app.extensions["repository"] = get_repository()
    app.register_blueprint(bp)

    @app.context_processor
    def inject_globals():
        return {
            "demo_mode": app.extensions["repository"].is_demo,
        }

    return app
