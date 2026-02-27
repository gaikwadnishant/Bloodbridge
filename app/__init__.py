from flask import Flask
from flask import send_from_directory, abort
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
import os

# Extensions
db = SQLAlchemy()


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    CORS(app)

    # Ensure instance folder exists (useful for SQLite in production)
    os.makedirs(app.instance_path, exist_ok=True)

    database_url = os.environ.get('DATABASE_URL')
    # Common provider format; SQLAlchemy expects postgresql://
    if database_url and database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)

    app.config.update(
        SECRET_KEY=os.environ.get('SECRET_KEY', 'dev-secret-key'),
        # Default to instance/bloodbridge.db so it is not stored next to source files
        SQLALCHEMY_DATABASE_URI=(
            database_url
            or f"sqlite:///{os.path.join(app.instance_path, 'bloodbridge.db')}"
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    from .routes import bp as api_bp  # noqa: E402
    app.register_blueprint(api_bp, url_prefix='/api')

    with app.app_context():
        from . import models  # noqa: F401
        db.create_all()
        # Lightweight migration for existing SQLite DB to add new donor columns
        try:
            from sqlalchemy import text  # type: ignore
            # Check and add donor table columns
            cols = {row[1] for row in db.session.execute(text("PRAGMA table_info(donor)")).all()}
            if 'status' not in cols:
                db.session.execute(text("ALTER TABLE donor ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'pending'"))
            if 'document_path' not in cols:
                db.session.execute(text("ALTER TABLE donor ADD COLUMN document_path VARCHAR(255)"))
            if 'last_lat' not in cols:
                db.session.execute(text("ALTER TABLE donor ADD COLUMN last_lat FLOAT"))
            if 'last_lng' not in cols:
                db.session.execute(text("ALTER TABLE donor ADD COLUMN last_lng FLOAT"))
            if 'last_loc_updated_at' not in cols:
                db.session.execute(text("ALTER TABLE donor ADD COLUMN last_loc_updated_at DATETIME"))
            
            # Check and add user table columns
            user_cols = {row[1] for row in db.session.execute(text("PRAGMA table_info(user)")).all()}
            if 'donor_id' not in user_cols:
                db.session.execute(text("ALTER TABLE user ADD COLUMN donor_id INTEGER"))
            
            db.session.commit()
        except Exception:
            # Best-effort; if this fails, app will still run for new DBs
            db.session.rollback()
        # Seed an admin if none exists and credentials are provided
        from .models import Admin  # type: ignore
        from werkzeug.security import generate_password_hash  # type: ignore
        admin_email = os.environ.get('ADMIN_EMAIL')
        admin_password = os.environ.get('ADMIN_PASSWORD')
        admin_name = os.environ.get('ADMIN_NAME', 'Site Admin')
        if not Admin.query.first() and admin_email and admin_password:
            admin = Admin(
                name=admin_name,
                email=admin_email,
                password_hash=generate_password_hash(admin_password)
            )
            db.session.add(admin)
            db.session.commit()

    @app.get('/health')
    def health():
        return {"status": "ok"}

    # Serve frontend HTML files from the project root for local development
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

    @app.get('/')
    def serve_home():
        return send_from_directory(project_root, 'Home.html')

    @app.get('/<path:filename>')
    def serve_static_files(filename: str):
        # IMPORTANT: prevent exposing source code / secrets via arbitrary file reads.
        # Only allow common static assets used by the HTML pages.
        normalized = filename.replace("\\", "/")

        # Block dotfiles and sensitive directories
        if any(part.startswith('.') for part in normalized.split('/') if part):
            abort(404)
        if normalized.startswith(('app/', 'instance/', 'venv/', '.venv/', '__pycache__/', '.git/')):
            abort(404)

        _, ext = os.path.splitext(normalized.lower())
        allowed_ext = {
            '.html', '.css', '.js',
            '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.ico',
            '.json', '.txt', '.map', '.webmanifest'
        }
        if ext not in allowed_ext:
            abort(404)

        return send_from_directory(project_root, normalized)

    return app
