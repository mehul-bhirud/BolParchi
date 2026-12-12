"""OCR failure type shared by every provider."""


class OcrFailed(Exception):
    """A provider could not produce a valid result; `code` is a short machine readable reason."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
