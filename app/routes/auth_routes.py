"""
app/routes/auth_routes.py

Authentication endpoints: register, login, refresh
"""
import logging
from flask import Blueprint, request, jsonify, g
from flask_jwt_extended import create_access_token, create_refresh_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash

from app import db
from app.models.models import User
from app.middleware.auth import admin_required

logger = logging.getLogger(__name__)
auth_bp = Blueprint("auth", __name__)


def _validate_register_input(data: dict):
    errors = []
    if not data.get("email") or "@" not in data["email"]:
        errors.append("Valid email is required")
    if not data.get("password") or len(data["password"]) < 8:
        errors.append("Password must be at least 8 characters")
    if not data.get("full_name") or len(data["full_name"].strip()) < 2:
        errors.append("Full name is required")
    if data.get("role") and data["role"] not in ("admin", "recruiter", "reviewer"):
        errors.append("Role must be admin, recruiter, or reviewer")
    return errors


@auth_bp.route("/register", methods=["POST"])
@admin_required
def register():
    """
    Register a new user (admin only).
    POST /api/v1/auth/register
    Body: { email, password, full_name, role }
    """
    data = request.get_json(silent=True) or {}
    errors = _validate_register_input(data)
    if errors:
        return jsonify({"error": "Validation failed", "details": errors}), 422

    if User.query.filter_by(email=data["email"].lower()).first():
        return jsonify({"error": "Email already registered"}), 409

    user = User(
        email=data["email"].lower().strip(),
        password_hash=generate_password_hash(data["password"], method="pbkdf2:sha256"),
        full_name=data["full_name"].strip(),
        role=data.get("role", "reviewer"),
    )
    db.session.add(user)
    db.session.commit()

    logger.info("New user registered: %s (role=%s)", user.email, user.role)
    return jsonify({"message": "User created", "user": user.to_dict()}), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    """
    Authenticate and receive JWT tokens.
    POST /api/v1/auth/login
    Body: { email, password }
    """
    data = request.get_json(silent=True) or {}

    if not data.get("email") or not data.get("password"):
        return jsonify({"error": "Email and password required"}), 400

    user = User.query.filter_by(email=data["email"].lower(), is_active=True).first()

    if not user or not check_password_hash(user.password_hash, data["password"]):
        logger.warning("Failed login attempt for email: %s", data.get("email"))
        return jsonify({"error": "Invalid credentials"}), 401

    additional_claims = {
        "role": user.role,
        "email": user.email,
        "full_name": user.full_name,
    }

    access_token = create_access_token(identity=user.id, additional_claims=additional_claims)
    refresh_token = create_refresh_token(identity=user.id)

    logger.info("User logged in: %s", user.email)
    return jsonify({
        "access_token": access_token,
        "refresh_token": refresh_token,
        "user": user.to_dict(),
    }), 200


@auth_bp.route("/refresh", methods=["POST"])
@jwt_required(refresh=True)
def refresh():
    """Refresh access token using refresh token."""
    from app.models.models import User
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    if not user or not user.is_active:
        return jsonify({"error": "User not found or inactive"}), 401

    access_token = create_access_token(
        identity=user.id,
        additional_claims={"role": user.role, "email": user.email}
    )
    return jsonify({"access_token": access_token}), 200


@auth_bp.route("/me", methods=["GET"])
@admin_required
def me():
    """Get current authenticated user info."""
    user = User.query.get(g.current_user_id)
    if not user:
        return jsonify({"error": "User not found"}), 404
    return jsonify({"user": user.to_dict()}), 200
