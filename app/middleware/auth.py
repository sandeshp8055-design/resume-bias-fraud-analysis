"""
app/middleware/auth.py

JWT Authentication + Role-Based Access Control (RBAC)
"""
import logging
from functools import wraps
from flask import jsonify, g
from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity, get_jwt

logger = logging.getLogger(__name__)

ROLE_HIERARCHY = {
    "admin":     3,
    "recruiter": 2,
    "reviewer":  1,
}


def jwt_required_custom(fn):
    """JWT auth decorator that loads user into flask.g."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            verify_jwt_in_request()
            identity = get_jwt_identity()
            claims = get_jwt()

            g.current_user_id = identity
            g.current_user_role = claims.get("role", "reviewer")
            g.current_user_email = claims.get("email", "")

        except Exception as e:
            logger.warning("JWT verification failed: %s", str(e))
            return jsonify({"error": "Authentication required", "code": 401}), 401

        return fn(*args, **kwargs)
    return wrapper


def require_role(*roles):
    """
    RBAC decorator — requires one of the listed roles.

    Usage:
        @require_role("admin", "recruiter")
        def my_route(): ...
    """
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                verify_jwt_in_request()
                claims = get_jwt()
                user_role = claims.get("role", "reviewer")
                g.current_user_id = get_jwt_identity()
                g.current_user_role = user_role
                g.current_user_email = claims.get("email", "")

                user_level = ROLE_HIERARCHY.get(user_role, 0)
                required_level = max(ROLE_HIERARCHY.get(r, 0) for r in roles)

                if user_level < required_level:
                    logger.warning(
                        "Access denied: user %s (role=%s) tried to access endpoint requiring %s",
                        g.current_user_id, user_role, roles
                    )
                    return jsonify({
                        "error": "Insufficient permissions",
                        "required_role": list(roles),
                        "code": 403
                    }), 403

            except Exception as e:
                logger.warning("Auth failed: %s", str(e))
                return jsonify({"error": "Authentication required", "code": 401}), 401

            return fn(*args, **kwargs)
        return wrapper
    return decorator


def admin_required(fn):
    return require_role("admin")(fn)


def recruiter_or_above(fn):
    return require_role("admin", "recruiter")(fn)
