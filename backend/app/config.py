import os

from dotenv import load_dotenv

load_dotenv()


def _required(name: str, min_length: int) -> str:
    value = os.environ.get(name, "")
    if len(value) < min_length:
        raise RuntimeError(
            f"Environment variable {name} must be set to at least {min_length} characters. See backend/.env.example."
        )
    return value


AUTH_SECRET = _required("AUTH_SECRET", 32)

# Staff logins: username -> (password, role, display name). The viewer login is optional.
STAFF = {
    os.environ.get("ADMIN_USERNAME", "admin"): (_required("ADMIN_PASSWORD", 10), "admin", "Administrator"),
}
if os.environ.get("VIEWER_PASSWORD"):
    STAFF[os.environ.get("VIEWER_USERNAME", "viewer")] = (_required("VIEWER_PASSWORD", 10), "viewer", "Executive")
