from app.providers.email import EmailDeliveryError, OutgoingEmail


class RecordingEmailSender:
    """Collects sent emails so a test can read the reset link; can be told to fail."""

    def __init__(
        self,
        *,
        fail: bool = False,
        unreachable: bool = False,
        cause: BaseException | None = None,
    ) -> None:
        self.cause = cause
        self.sent: list[OutgoingEmail] = []
        self.fail = fail
        self.unreachable = unreachable
        self.checks = 0

    def check(self) -> None:
        self.checks += 1
        if self.unreachable:
            raise EmailDeliveryError("The mail server cannot be reached.")

    def send(self, email: OutgoingEmail) -> None:
        if self.fail:
            raise EmailDeliveryError("The email could not be sent.") from self.cause
        self.sent.append(email)

    def token_in_last_email(self) -> str:
        body = self.sent[-1].body
        return body.split("#token=", 1)[1].split()[0]


def code_in_last_email(sender: RecordingEmailSender) -> str:
    body = sender.sent[-1].body
    return body.split("verification code is ", 1)[1].split()[0]
