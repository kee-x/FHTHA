class SafeError(Exception):
    """Only these fixed messages may cross the execution boundary."""

    def __init__(self, message: str, code: str = 'error', recoverable: bool = False,
                 attempted_sql: str | None = None, completed: bool = False):
        super().__init__(message)
        self.code = code
        self.recoverable = recoverable
        self.attempted_sql = attempted_sql
        self.completed = completed
        self.execution_ms = 0.0
