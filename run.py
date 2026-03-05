"""
Entry point for development server.
For production, use:
gunicorn "run:app" -w 4 -b 0.0.0.0:5000
"""

from app import create_app, db

app = create_app()

if __name__ == "__main__":
    with app.app_context():
        db.create_all()

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )