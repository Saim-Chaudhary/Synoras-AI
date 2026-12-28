"""Which new passwords are refused (BR-10, made stricter after round 1 testing: BUG-09).

Length alone let through "password", "12345678" and eight spaces. These are the first
guesses an attacker tries, so they are refused when a password is SET. Logging in with an
older password still works.
"""

MIN_PASSWORD_LENGTH = 8  # BR-10

# A short list of the most used passwords of 8 characters or more (compared in lower case).
COMMON_PASSWORDS = frozenset(
    """
    password password1 password12 password123 passw0rd p@ssw0rd p@ssword
    12345678 123456789 1234567890 87654321 11111111 00000000 88888888 12341234 123123123
    1q2w3e4r 1qaz2wsx qwertyui qwertyuiop qwerty12 qwerty123 asdfghjk asdfasdf zxcvbnm1
    abcd1234 abc12345 abcdefgh aaaaaaaa iloveyou iloveyou1 sunshine princess football
    baseball superman computer internet welcome1 welcome123 admin123 admin1234
    letmein1 whatever trustno1 pakistan pakistan123 synoras123
    """.split()
)


def password_problem(password: str, too_short: str = "Password is too short") -> str | None:
    """Why this password may not be used, or None when it is fine."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return too_short
    if not password.strip():
        return "Password cannot be only spaces."
    if password.lower() in COMMON_PASSWORDS:
        return "This password is very common and easy to guess. Choose another one."
    return None
