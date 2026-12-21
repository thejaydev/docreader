from app.core.errors import ApiError


class DatasetNotFoundError(ApiError):
    status_code = 404
    code = "not_found"
    public_message = "No such question set."


class RunNotFoundError(ApiError):
    status_code = 404
    code = "not_found"
    public_message = "No such evaluation run."


class RunInProgressError(ApiError):
    status_code = 409
    code = "run_in_progress"
    public_message = "Another evaluation run has not finished yet."


class RunFinishedError(ApiError):
    status_code = 409
    code = "run_finished"
    public_message = "That run has already finished."


class EvaluationUnavailableError(ApiError):
    status_code = 503
    code = "evaluation_unavailable"
    public_message = "Evaluation is not available on this server."


class JudgeUnavailableError(ApiError):
    status_code = 409
    code = "judge_unavailable"
    public_message = "RAGAS or the judge model is not installed, or Ollama is not running."


class CaseNotFoundError(ApiError):
    status_code = 404
    code = "not_found"
    public_message = "No such question in this set."


class SetNotApprovedError(ApiError):
    status_code = 409
    code = "set_not_approved"
    public_message = "Approve the question set before running it."


class SetLockedError(ApiError):
    status_code = 409
    code = "set_locked"
    public_message = "Built-in and approved sets cannot be changed."


class EmptySetError(ApiError):
    status_code = 409
    code = "set_empty"
    public_message = "Add at least one question before approving."


class SetLimitError(ApiError):
    status_code = 409
    code = "set_limit"
    public_message = "Too many uploaded sets. Delete one first."


class QuestionLimitError(ApiError):
    status_code = 409
    code = "question_limit"
    public_message = "This set already has the most questions allowed."


class NoTextError(ApiError):
    status_code = 422
    code = "no_text"
    public_message = "The PDF has no text to read. Scanned pages are not supported."


class PageWithoutTextError(ApiError):
    status_code = 422
    code = "invalid_pages"
    public_message = "Every answer page must be a page of this PDF that has text."


class QuestionPagesError(ApiError):
    status_code = 422
    code = "invalid_pages"
    public_message = (
        "Give answer pages for an answerable question, and none for an unanswerable one."
    )


class AnswerModelNotAllowedError(ApiError):
    status_code = 422
    code = "answer_model_not_allowed"
    public_message = "Answers can only be written by one of the models this server is set up with."
