"""Expected failures have stable codes and safe, shopper-readable messages."""
class Problem(Exception):
    def __init__(self, status: int, code: str, message: str, details=None):
        self.details = details or {}
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)
