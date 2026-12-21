import unicodedata

_LOWERCASE = "Ll"
_UPPERCASE = "Lu"
_DECIMAL_DIGIT = "Nd"
_LETTER_OR_NUMBER = "LN"


def missing_password_requirements(password: str) -> list[str]:
    """Plain-words list of the character kinds a new password still lacks."""
    categories = [unicodedata.category(character) for character in password]
    has_special = any(
        category[0] not in _LETTER_OR_NUMBER and not character.isspace()
        for character, category in zip(password, categories, strict=True)
    )
    missing: list[str] = []
    if _LOWERCASE not in categories:
        missing.append("a lowercase letter")
    if _UPPERCASE not in categories:
        missing.append("an uppercase letter")
    if _DECIMAL_DIGIT not in categories:
        missing.append("a number")
    if not has_special:
        missing.append("a special character")
    return missing
