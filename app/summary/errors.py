class UnsupportedAttachmentError(Exception):
    """Raised when an attachment MIME type cannot be processed."""


class AttachmentDownloadError(Exception):
    """Raised when file download from Telegram fails."""


class TextExtractionError(Exception):
    """Raised when text extraction (OCR/PDF) fails."""
