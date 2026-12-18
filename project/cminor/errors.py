class CompileError(Exception):
    """One diagnostic. category is one of the SRS CM-DIA-002 names,
    pos is (line, column) in the source, or None when there is no location."""

    def __init__(self, category, message, pos=None):
        super().__init__(message)
        self.category = category
        self.message = message
        self.pos = pos


class Failed(Exception):
    """Raised by a compiler stage that found one or more errors."""

    def __init__(self, errors):
        super().__init__(f'{len(errors)} error(s)')
        self.errors = errors
