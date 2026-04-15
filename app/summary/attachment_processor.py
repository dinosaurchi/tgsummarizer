import asyncio
from pathlib import Path

import pytesseract
from pdfminer.high_level import extract_text as pdfminer_extract_text
from PIL import Image

from app.summary.errors import (
    AttachmentDownloadError,
    TextExtractionError,
    UnsupportedAttachmentError,
)


class AttachmentProcessor:
    """Extracts text from Telegram file attachments."""

    def __init__(
        self,
        bot,
        temp_dir: str,
        *,
        download_timeout: float = 60.0,
        ocr_timeout: float = 120.0,
        pdf_timeout: float = 60.0,
    ) -> None:
        self.bot = bot
        self.temp_dir = temp_dir
        self.download_timeout = download_timeout
        self.ocr_timeout = ocr_timeout
        self.pdf_timeout = pdf_timeout

    def _get_mime_type_from_extension(self, filename: str | None) -> str | None:
        """Detect MIME type from file extension."""
        if not filename:
            return None
        ext_map = {
            ".txt": "text/plain",
            ".md": "text/markdown",
            ".csv": "text/csv",
            ".json": "application/json",
            ".xml": "text/xml",
            ".html": "text/html",
            ".htm": "text/html",
            ".log": "text/x-log",
            ".pdf": "application/pdf",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".gif": "image/gif",
            ".bmp": "image/bmp",
            ".webp": "image/webp",
        }
        lower = filename.lower()
        for ext, mime in ext_map.items():
            if lower.endswith(ext):
                return mime
        return None

    def _build_storage_path(self, chat_id: int, message_id: int, filename: str) -> Path:
        """Build the storage path for a downloaded file."""
        base = Path(self.temp_dir) / f"tgsum-attachments/{chat_id}/{message_id}"
        base.mkdir(parents=True, exist_ok=True)
        return base / filename

    async def process(
        self,
        file_id: str,
        mime_type: str | None,
        filename: str | None,
        chat_id: int = 0,
        message_id: int = 0,
    ) -> str:
        """Download and extract text from a Telegram file.

        Returns the extracted text content.
        Raises UnsupportedAttachmentError for unsupported types.
        Raises AttachmentDownloadError if download fails.
        Raises TextExtractionError if extraction fails.
        """
        # Determine final MIME type
        final_mime = mime_type or self._get_mime_type_from_extension(filename)

        # Check if supported
        supported_text = {
            "text/plain",
            "text/markdown",
            "text/csv",
            "application/json",
            "text/xml",
            "text/html",
            "text/x-log",
        }
        supported_image = {"image/jpeg", "image/png", "image/gif", "image/bmp", "image/webp"}
        supported_pdf = {"application/pdf"}

        if final_mime is None:
            raise UnsupportedAttachmentError(f"Cannot determine MIME type for file: {filename}")

        if (
            final_mime not in supported_text
            and final_mime not in supported_image
            and final_mime not in supported_pdf
        ):
            raise UnsupportedAttachmentError(f"Unsupported attachment type: {final_mime}")

        # Build download path
        safe_filename = (filename or "attachment").replace("/", "_").replace("\\", "_")
        local_path = self._build_storage_path(chat_id, message_id, safe_filename)

        # Download file
        try:
            async with asyncio.timeout(self.download_timeout):
                downloaded = await self.bot.get_file(file_id)
                await self.bot.download_file(downloaded.file_path, local_path)
        except TimeoutError as e:
            raise AttachmentDownloadError(
                f"Timeout downloading file (>{self.download_timeout}s)"
            ) from e
        except Exception as e:
            raise AttachmentDownloadError(f"Failed to download file: {e}") from e

        # Check file size (>20MB = skip)
        try:
            size = local_path.stat().st_size
            if size > 20 * 1024 * 1024:
                local_path.unlink(missing_ok=True)
                raise UnsupportedAttachmentError(f"File too large (>20MB): {filename}")
        except FileNotFoundError as e:
            raise AttachmentDownloadError("File was not downloaded properly") from e

        # Extract text based on MIME type
        extracted = ""
        try:
            if final_mime in supported_text:
                extracted = local_path.read_text(encoding="utf-8", errors="replace")
            elif final_mime == "application/pdf":
                async with asyncio.timeout(self.pdf_timeout):
                    extracted = pdfminer_extract_text(str(local_path))
                # Fall back to OCR if PDF text extraction returns empty
                if not extracted.strip():
                    extracted = await self._ocr_image(local_path)
            elif final_mime in supported_image:
                extracted = await self._ocr_image(local_path)
        except TimeoutError as e:
            local_path.unlink(missing_ok=True)
            raise TextExtractionError(f"Timeout during text extraction: {e}") from e
        except Exception as e:
            local_path.unlink(missing_ok=True)
            raise TextExtractionError(f"Failed to extract text: {e}") from e
        finally:
            # Always clean up temp file
            local_path.unlink(missing_ok=True)

        return extracted

    async def _ocr_image(self, image_path: Path) -> str:
        """Perform OCR on an image file."""
        async with asyncio.timeout(self.ocr_timeout):
            image = Image.open(image_path)
            text = pytesseract.image_to_string(image, lang="eng")
            return text
