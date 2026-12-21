from enum import StrEnum


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class VersionState(StrEnum):
    BUILDING = "building"
    READY = "ready"
    FAILED = "failed"


class IndexStatus(StrEnum):
    READY = "ready"
    INDEXING = "indexing"
    FAILED = "failed"
    NEEDS_REINDEX = "needs_reindex"


ACTIVE_JOB_STATES = (JobState.QUEUED, JobState.RUNNING)
MAX_FILE_NAME_LENGTH = 255
MAX_QUERY_LENGTH = 1000
# Room for the multipart boundaries and form fields around the file itself.
MULTIPART_OVERHEAD_BYTES = 64 * 1024
