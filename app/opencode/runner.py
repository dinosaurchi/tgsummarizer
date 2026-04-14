class OpenCodeRunner:
    """Single future boundary for local OpenCode CLI integration."""

    def run(self, *_: object, **__: object) -> str:
        raise NotImplementedError("OpenCode CLI integration will be implemented in later passes.")
