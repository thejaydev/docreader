import pytest
from pydantic import ValidationError

from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
)
from app.schemas.users import CreateUserRequest
from app.schemas.users import ResetPasswordRequest as AdminResetRequest

EMAIL = "kavita.joshi@vnsgu.ac.in"
STRONG = "Harbour-Lantern-58!"
TOKEN = "kT3mQz9RvX1pWb7YcNd4HfLs8AeJg2UoZi5Tt0QxMn6"


def register(password: str) -> RegisterRequest:
    return RegisterRequest(email=EMAIL, password=password)


def message_for(password: str) -> str:
    with pytest.raises(ValidationError) as caught:
        register(password)
    return str(caught.value)


class TestEachRule:
    def test_accepts_a_password_that_meets_every_rule(self) -> None:
        assert register(STRONG).password.get_secret_value() == STRONG

    def test_needs_a_lowercase_letter(self) -> None:
        assert "lowercase" in message_for("HARBOUR-LANTERN-58!")

    def test_needs_an_uppercase_letter(self) -> None:
        assert "uppercase" in message_for("harbour-lantern-58!")

    def test_needs_a_number(self) -> None:
        assert "number" in message_for("Harbour-Lantern-Quiet!")

    def test_needs_a_special_character(self) -> None:
        assert "special" in message_for("HarbourLantern5858")

    def test_reports_every_missing_kind_at_once(self) -> None:
        text = message_for("aaaaaaaaaaaaaaaa")

        assert "uppercase" in text
        assert "number" in text
        assert "special" in text
        assert "lowercase" not in text

    def test_still_needs_twelve_characters(self) -> None:
        with pytest.raises(ValidationError, match="password"):
            register("Aa1!aaaaaaa")
        register("Aa1!aaaaaaaa")

    def test_still_stops_at_128_characters(self) -> None:
        register("Aa1!" + "a" * 124)
        with pytest.raises(ValidationError, match="password"):
            register("Aa1!" + "a" * 125)


class TestWhatCounts:
    @pytest.mark.parametrize("special", list("!@#$%^&*()-_=+[]{};:'\",.<>/?\\|`~€£§"))
    def test_punctuation_and_symbols_are_special_characters(self, special: str) -> None:
        register(f"Harbour58Lantern{special}")

    def test_a_space_alone_is_not_a_special_character(self) -> None:
        assert "special" in message_for("Harbour Lantern 58")

    def test_letters_of_other_alphabets_count_as_upper_and_lower_case(self) -> None:
        register("Привет мир 58!")
        register("Ünïcödé-Pässwörd-9")

    def test_a_letter_without_case_does_not_count_as_either(self) -> None:
        assert "uppercase" in message_for("日本語のパスワード58!x")

    def test_non_ascii_digits_count_as_numbers(self) -> None:
        register("Harbour-Lantern-٥٨!")


class TestWhereTheRulesApply:
    def test_registration_change_reset_and_admin_actions_all_enforce_them(self) -> None:
        weak = "harbour-lantern-58"
        with pytest.raises(ValidationError, match="uppercase"):
            ChangePasswordRequest(current_password="anything-at-all-1", new_password=weak)
        with pytest.raises(ValidationError, match="uppercase"):
            ResetPasswordRequest(token=TOKEN, new_password=weak)
        with pytest.raises(ValidationError, match="uppercase"):
            CreateUserRequest(email=EMAIL, password=weak)
        with pytest.raises(ValidationError, match="uppercase"):
            AdminResetRequest(new_password=weak)

    def test_signing_in_never_applies_them_so_older_passwords_still_work(self) -> None:
        LoginRequest(email=EMAIL, password="all-lowercase-and-old")

    def test_the_current_password_in_a_change_request_is_not_held_to_them(self) -> None:
        ChangePasswordRequest(current_password="old simple password", new_password=STRONG)
