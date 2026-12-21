from enum import StrEnum

MAX_CHAT_TITLE_LENGTH = 200
DEFAULT_CHAT_TITLE = "New chat"
AUTO_TITLE_LENGTH = 60
MAX_MESSAGE_LENGTH = 4000
SOURCE_EXCERPT_LENGTH = 300
# Whole messages that are not questions about documents. Search always returns its nearest
# passages however unrelated, and no distance cut-off separates these from vague questions.
SMALL_TALK_PHRASES = frozenset(
    {
        "hi",
        "hii",
        "hey",
        "hello",
        "hi there",
        "hey there",
        "hello there",
        "namaste",
        "good morning",
        "good afternoon",
        "good evening",
        "good night",
        "how are you",
        "who are you",
        "what are you",
        "what can you do",
        "help",
        "thanks",
        "thank you",
        "thanks a lot",
        "ok",
        "okay",
        "great",
        "nice",
        "cool",
        "bye",
        "goodbye",
    }
)


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class MessageStatus(StrEnum):
    STREAMING = "streaming"
    COMPLETE = "complete"
    STOPPED = "stopped"
    FAILED = "failed"
    NO_SOURCES = "no_sources"
