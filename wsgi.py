"""
WSGI entrypoint for production servers (PythonAnywhere/uWSGI/Gunicorn, etc.).
"""

from app import create_app

app = create_app()

# Some hosts expect the WSGI callable to be named `application`
application = app


