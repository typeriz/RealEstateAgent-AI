import logging
from datetime import datetime
from typing import Dict, Any

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("auth_audit")

def log_auth_event(event_type: str, user_info: Dict[str, Any], details: Dict[str, Any] = None):
    """Log authentication events for audit purposes."""
    event_data = {
        "event_type": event_type,
        "timestamp": datetime.now().isoformat(),
        "user_info": user_info,
        "details": details or {}
    }
    logger.info(f"Authentication event: {event_data}")

def log_login_success(user_id: int, username: str):
    """Log successful login."""
    log_auth_event("login_success", {"user_id": user_id, "username": username})

def log_login_failure(username: str, ip_address: str):
    """Log failed login attempt."""
    log_auth_event("login_failure", {"username": username}, {"ip_address": ip_address})

def log_user_registration(user_id: int, username: str):
    """Log user registration."""
    log_auth_event("user_registration", {"user_id": user_id, "username": username})