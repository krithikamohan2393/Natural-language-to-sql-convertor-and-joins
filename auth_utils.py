import re


def valid_password(pw: str):
    """
    Returns (True, "") on success or (False, error_message) on failure.
    Rules:
      - Minimum 8 characters
      - First letter must be uppercase
      - Must contain at least one digit
      - Must contain at least one special character
    """
    if len(pw) < 8:
        return False, "Password must be at least 8 characters."
    if not pw[0].isupper():
        return False, "First letter must be uppercase (e.g. Admin@123)."
    if not re.search(r"\d", pw):
        return False, "Password must contain at least one number."
    if not re.search(r'[!@#$%^&*(),.?\":{}|<>]', pw):
        return False, "Password must contain at least one special character."
    return True, ""