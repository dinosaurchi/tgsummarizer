class ResultParser:
    """Placeholder for future OpenCode result validation/parsing."""

    def parse(self, raw: str) -> str:
        if not raw.strip():
            raise ValueError("OpenCode result must not be empty")
        return raw.strip()
