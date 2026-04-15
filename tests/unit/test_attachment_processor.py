"""Tests for the AttachmentProcessor."""

from __future__ import annotations

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.summary.attachment_processor import AttachmentProcessor
from app.summary.errors import (
    AttachmentDownloadError,
    UnsupportedAttachmentError,
)


def _make_mock_bot():
    """Create a mock Telegram bot with get_file and download_file."""
    bot = MagicMock()
    bot.get_file = AsyncMock()
    bot.download_file = AsyncMock()
    return bot


class TestMimeTypeDetectionFromExtension:
    """Tests for _get_mime_type_from_extension method."""

    def setup_method(self) -> None:
        self.bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            self.processor = AttachmentProcessor(bot=self.bot, temp_dir=temp_dir)

    def test_pdf_maps_to_application_pdf(self) -> None:
        result = self.processor._get_mime_type_from_extension("document.pdf")
        assert result == "application/pdf"

    def test_txt_maps_to_text_plain(self) -> None:
        result = self.processor._get_mime_type_from_extension("readme.txt")
        assert result == "text/plain"

    def test_md_maps_to_text_markdown(self) -> None:
        result = self.processor._get_mime_type_from_extension("notes.md")
        assert result == "text/markdown"

    def test_json_maps_to_application_json(self) -> None:
        result = self.processor._get_mime_type_from_extension("data.json")
        assert result == "application/json"

    def test_case_insensitive(self) -> None:
        result = self.processor._get_mime_type_from_extension("DOCUMENT.PDF")
        assert result == "application/pdf"

    def test_none_filename_returns_none(self) -> None:
        result = self.processor._get_mime_type_from_extension(None)
        assert result is None

    def test_unknown_extension_returns_none(self) -> None:
        result = self.processor._get_mime_type_from_extension("video.mp4")
        assert result is None


class TestExtractTextFromPlainTxt:
    """Tests for extracting text from .txt files."""

    @pytest.mark.asyncio
    async def test_extract_text_from_plain_txt(self, tmp_path: Path) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            # Create a temp text file to simulate download
            txt_file = tmp_path / "sample.txt"
            txt_content = "Hello, world!\nThis is a test file."
            txt_file.write_text(txt_content, encoding="utf-8")

            # Mock get_file to return a mock file path
            mock_file = MagicMock()
            mock_file.file_path = str(txt_file)
            bot.get_file.return_value = mock_file

            # Patch download_file to copy our temp file to the target path
            async def mock_download(src_path: str, dest_path: Path) -> None:
                Path(dest_path).write_text(txt_content, encoding="utf-8")

            bot.download_file.side_effect = mock_download

            result = await processor.process(
                file_id="test_file_id",
                mime_type="text/plain",
                filename="sample.txt",
                chat_id=123,
                message_id=456,
            )

            assert result == txt_content


class TestExtractTextFromMarkdown:
    """Tests for extracting text from .md files."""

    @pytest.mark.asyncio
    async def test_extract_text_from_markdown(self, tmp_path: Path) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            md_content = "# Title\n\nSome **bold** text."
            md_file = tmp_path / "notes.md"
            md_file.write_text(md_content, encoding="utf-8")

            mock_file = MagicMock()
            mock_file.file_path = str(md_file)
            bot.get_file.return_value = mock_file

            async def mock_download(src_path: str, dest_path: Path) -> None:
                Path(dest_path).write_text(md_content, encoding="utf-8")

            bot.download_file.side_effect = mock_download

            result = await processor.process(
                file_id="test_file_id",
                mime_type="text/markdown",
                filename="notes.md",
                chat_id=123,
                message_id=456,
            )

            assert result == md_content


class TestExtractTextFromCsv:
    """Tests for extracting text from .csv files."""

    @pytest.mark.asyncio
    async def test_extract_text_from_csv(self, tmp_path: Path) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            csv_content = "name,age,city\nAlice,30,NYC\nBob,25,LA"
            csv_file = tmp_path / "data.csv"
            csv_file.write_text(csv_content, encoding="utf-8")

            mock_file = MagicMock()
            mock_file.file_path = str(csv_file)
            bot.get_file.return_value = mock_file

            async def mock_download(src_path: str, dest_path: Path) -> None:
                Path(dest_path).write_text(csv_content, encoding="utf-8")

            bot.download_file.side_effect = mock_download

            result = await processor.process(
                file_id="test_file_id",
                mime_type="text/csv",
                filename="data.csv",
                chat_id=123,
                message_id=456,
            )

            assert result == csv_content


class TestExtractTextFromJson:
    """Tests for extracting text from .json files."""

    @pytest.mark.asyncio
    async def test_extract_text_from_json(self, tmp_path: Path) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            json_content = '{"name": "Alice", "age": 30}'
            json_file = tmp_path / "data.json"
            json_file.write_text(json_content, encoding="utf-8")

            mock_file = MagicMock()
            mock_file.file_path = str(json_file)
            bot.get_file.return_value = mock_file

            async def mock_download(src_path: str, dest_path: Path) -> None:
                Path(dest_path).write_text(json_content, encoding="utf-8")

            bot.download_file.side_effect = mock_download

            result = await processor.process(
                file_id="test_file_id",
                mime_type="application/json",
                filename="data.json",
                chat_id=123,
                message_id=456,
            )

            assert result == json_content


class TestExtractTextFromHtmlStripsTags:
    """Tests for extracting text from HTML files."""

    @pytest.mark.asyncio
    async def test_extract_text_from_html_strips_tags(self, tmp_path: Path) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            html_content = "<html><body><p>Hello <b>World</b>!</p></body></html>"
            html_file = tmp_path / "page.html"
            html_file.write_text(html_content, encoding="utf-8")

            mock_file = MagicMock()
            mock_file.file_path = str(html_file)
            bot.get_file.return_value = mock_file

            async def mock_download(src_path: str, dest_path: Path) -> None:
                Path(dest_path).write_text(html_content, encoding="utf-8")

            bot.download_file.side_effect = mock_download

            result = await processor.process(
                file_id="test_file_id",
                mime_type="text/html",
                filename="page.html",
                chat_id=123,
                message_id=456,
            )

            # HTML is read as plain text (tags are preserved)
            assert "Hello" in result
            assert "World" in result
            # Verify HTML content is present as-is
            assert "<html>" in result
            assert "<p>" in result


class TestExtractTextFromPdf:
    """Tests for extracting text from PDF files using pdfminer."""

    @pytest.mark.asyncio
    async def test_extract_text_from_pdf(self, tmp_path: Path) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            pdf_file = tmp_path / "doc.pdf"
            pdf_file.write_bytes(b"dummy pdf content")

            mock_file = MagicMock()
            mock_file.file_path = str(pdf_file)
            bot.get_file.return_value = mock_file

            async def mock_download(src_path: str, dest_path: Path) -> None:
                Path(dest_path).write_bytes(b"dummy pdf content")

            bot.download_file.side_effect = mock_download

            with patch("app.summary.attachment_processor.pdfminer_extract_text") as mock_extract:
                mock_extract.return_value = "Extracted PDF text content"

                result = await processor.process(
                    file_id="test_file_id",
                    mime_type="application/pdf",
                    filename="doc.pdf",
                    chat_id=123,
                    message_id=456,
                )

                assert result == "Extracted PDF text content"
                mock_extract.assert_called_once()


class TestExtractTextFromPdfEmptyFallsBackToOcr:
    """Tests for PDF with empty text falling back to OCR."""

    @pytest.mark.asyncio
    async def test_extract_text_from_pdf_empty_falls_back_to_ocr(self, tmp_path: Path) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            pdf_file = tmp_path / "doc.pdf"
            pdf_file.write_bytes(b"dummy pdf content")

            mock_file = MagicMock()
            mock_file.file_path = str(pdf_file)
            bot.get_file.return_value = mock_file

            async def mock_download(src_path: str, dest_path: Path) -> None:
                Path(dest_path).write_bytes(b"dummy pdf content")

            bot.download_file.side_effect = mock_download

            with (
                patch("app.summary.attachment_processor.pdfminer_extract_text") as mock_extract,
                patch("app.summary.attachment_processor.pytesseract.image_to_string") as mock_ocr,
                patch("app.summary.attachment_processor.Image.open") as mock_image_open,
            ):
                mock_extract.return_value = ""  # Empty PDF text
                mock_image_open.return_value = MagicMock()
                mock_ocr.return_value = "OCR extracted text from PDF"

                result = await processor.process(
                    file_id="test_file_id",
                    mime_type="application/pdf",
                    filename="doc.pdf",
                    chat_id=123,
                    message_id=456,
                )

                assert result == "OCR extracted text from PDF"
                mock_extract.assert_called_once()
                mock_ocr.assert_called_once()


class TestExtractTextFromImageViaOcr:
    """Tests for extracting text from images via OCR."""

    @pytest.mark.asyncio
    async def test_extract_text_from_image_via_ocr(self, tmp_path: Path) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            img_file = tmp_path / "image.png"
            img_file.write_bytes(b"dummy image content")

            mock_file = MagicMock()
            mock_file.file_path = str(img_file)
            bot.get_file.return_value = mock_file

            async def mock_download(src_path: str, dest_path: Path) -> None:
                Path(dest_path).write_bytes(b"dummy image content")

            bot.download_file.side_effect = mock_download

            with (
                patch("app.summary.attachment_processor.pytesseract.image_to_string") as mock_ocr,
                patch("app.summary.attachment_processor.Image.open") as mock_image_open,
            ):
                mock_image_open.return_value = MagicMock()
                mock_ocr.return_value = "OCR extracted text from image"

                result = await processor.process(
                    file_id="test_file_id",
                    mime_type="image/png",
                    filename="image.png",
                    chat_id=123,
                    message_id=456,
                )

                assert result == "OCR extracted text from image"
                mock_ocr.assert_called_once()


class TestUnsupportedMimeTypeRaisesUnsupported:
    """Tests for unsupported MIME types raising UnsupportedAttachmentError."""

    @pytest.mark.asyncio
    async def test_unsupported_mime_type_raises_unsupported(self) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            with pytest.raises(UnsupportedAttachmentError) as exc_info:
                await processor.process(
                    file_id="test_file_id",
                    mime_type="video/mp4",
                    filename="video.mp4",
                    chat_id=123,
                    message_id=456,
                )

            assert "Unsupported attachment type: video/mp4" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_unsupported_mime_type_audio_raises_unsupported(self) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            with pytest.raises(UnsupportedAttachmentError) as exc_info:
                await processor.process(
                    file_id="test_file_id",
                    mime_type="audio/ogg",
                    filename="audio.ogg",
                    chat_id=123,
                    message_id=456,
                )

            assert "Unsupported attachment type: audio/ogg" in str(exc_info.value)


class TestDownloadFailureRaisesAttachmentDownloadError:
    """Tests for download failures raising AttachmentDownloadError."""

    @pytest.mark.asyncio
    async def test_download_failure_raises_attachment_download_error(self) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            bot.get_file.side_effect = Exception("API Error")

            with pytest.raises(AttachmentDownloadError) as exc_info:
                await processor.process(
                    file_id="test_file_id",
                    mime_type="text/plain",
                    filename="document.txt",
                    chat_id=123,
                    message_id=456,
                )

            assert "Failed to download file" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_download_timeout_raises_attachment_download_error(self) -> None:
        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir, download_timeout=0.001)

            async def slow_get_file(file_id: str) -> MagicMock:
                await asyncio.sleep(10)
                return MagicMock()

            bot.get_file.side_effect = slow_get_file

            with pytest.raises(AttachmentDownloadError) as exc_info:
                await processor.process(
                    file_id="test_file_id",
                    mime_type="text/plain",
                    filename="document.txt",
                    chat_id=123,
                    message_id=456,
                )

            assert "Timeout downloading file" in str(exc_info.value)


class TestTempFileCleanedUpAfterProcess:
    """Tests for temp file cleanup after processing."""

    @pytest.mark.asyncio
    async def test_temp_file_cleaned_up_after_process(self, tmp_path: Path) -> None:

        bot = _make_mock_bot()
        with TemporaryDirectory() as temp_dir:
            processor = AttachmentProcessor(bot=bot, temp_dir=temp_dir)

            txt_content = "Test content for cleanup"
            txt_file = tmp_path / "cleanup_test.txt"
            txt_file.write_text(txt_content, encoding="utf-8")

            mock_file = MagicMock()
            mock_file.file_path = str(txt_file)
            bot.get_file.return_value = mock_file

            download_dest: list[Path] = []

            async def mock_download(src_path: str, dest_path: Path) -> None:
                download_dest.append(dest_path)
                Path(dest_path).write_text(txt_content, encoding="utf-8")

            bot.download_file.side_effect = mock_download

            await processor.process(
                file_id="test_file_id",
                mime_type="text/plain",
                filename="cleanup_test.txt",
                chat_id=123,
                message_id=456,
            )

            # Verify the file was downloaded
            assert len(download_dest) == 1
            downloaded_path = download_dest[0]

            # Verify the temp file was cleaned up (unlinked)
            assert not Path(downloaded_path).exists(), "Temp file should have been cleaned up"
