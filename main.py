import os
from datetime import timedelta
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_jwt_extended import (
    JWTManager,
    create_access_token,
    create_refresh_token,
    jwt_required,
    get_jwt_identity
)
from werkzeug.exceptions import HTTPException

# Database
from app import db

# Blueprints
from app.routes.analytics_routes import analytics_bp
from app.routes.screening_routes import screening_bp
from app.routes.resume_routes import resume_bp
from app.routes.auth_routes import auth_bp


# ---------------------------------------------------
# App Initialization
# ---------------------------------------------------

app = Flask(__name__)

app.config["JWT_SECRET_KEY"] = os.getenv(
    "JWT_SECRET_KEY",
    "super-secret-key-change-this"
)

app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=9)

app.config["JWT_REFRESH_TOKEN_EXPIRES"] = timedelta(days=30)
app.config["SQLALCHEMY_DATABASE_URI"] = "mysql+pymysql://root:Admin%40123@localhost:3306/bias_reduction_db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False


# Initialize extensions
db.init_app(app)
CORS(app)
jwt = JWTManager(app)


# ---------------------------------------------------
# Register Blueprints
# ---------------------------------------------------

app.register_blueprint(auth_bp, url_prefix="/api/v1/auth")
app.register_blueprint(resume_bp, url_prefix="/api/v1/resumes")
app.register_blueprint(screening_bp, url_prefix="/api/v1/screening")
app.register_blueprint(analytics_bp, url_prefix="/api/v1/analytics")


# ---------------------------------------------------
# Basic Routes
# ---------------------------------------------------

@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "message": "Bias Reduction API Running"
    }), 200


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "success",
        "message": "API is running"
    }), 200


# ---------------------------------------------------
# Authentication
# ---------------------------------------------------

@app.route("/login", methods=["POST"])
def login():

    data = request.get_json()

    if not data or "username" not in data or "password" not in data:
        return jsonify({"error": "Username and password required"}), 400

    if data["username"] == "admin" and data["password"] == "admin123":

        access_token = create_access_token(identity=data["username"])

        refresh_token = create_refresh_token(identity=data["username"])

        return jsonify({
            "message": "Login successful",
            "access_token": access_token,
            "refresh_token": refresh_token
        }), 200

    return jsonify({"error": "Invalid credentials"}), 401


# ---------------------------------------------------
# Refresh Token API
# ---------------------------------------------------

@app.route("/refresh", methods=["POST"])
@jwt_required(refresh=True)
def refresh():

    current_user = get_jwt_identity()

    new_access_token = create_access_token(identity=current_user)

    return jsonify({
        "access_token": new_access_token
    }), 200


# ---------------------------------------------------
# Protected Route
# ---------------------------------------------------

@app.route("/protected", methods=["GET"])
@jwt_required()
def protected():

    return jsonify({
        "message": "Access granted",
        "user": get_jwt_identity()
    }), 200


# ---------------------------------------------------
# Error Handling
# ---------------------------------------------------

@app.errorhandler(HTTPException)
def handle_http_exception(e):
    return jsonify({"error": e.description}), e.code


@app.errorhandler(Exception)
def handle_general_exception(e):
    return jsonify({"error": "Internal server error"}), 500


# ---------------------------------------------------
# Run Server
# ---------------------------------------------------

if __name__ == "__main__":

    with app.app_context():
        db.create_all()

    # IMPORTANT → Allows access from IP address
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )