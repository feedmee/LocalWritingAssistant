"""Safe, in-memory attachment classification for the Chat surface."""

import tempfile
import unittest
from pathlib import Path

import chat_attachments


class ChatAttachmentTests(unittest.TestCase):
    def test_classifies_audio_and_image_without_reading_content(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            audio = folder / "meeting.wav"
            image = folder / "diagram.png"
            audio.write_bytes(b"RIFF")
            image.write_bytes(b"PNG")

            self.assertEqual(chat_attachments.classify(audio).kind,
                             chat_attachments.AttachmentKind.AUDIO)
            self.assertEqual(chat_attachments.classify(image).kind,
                             chat_attachments.AttachmentKind.IMAGE)

    def test_source_files_are_no_longer_chat_attachments(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "main.py"
            source.write_text("print('hello')", encoding="utf-8")
            with self.assertRaises(chat_attachments.AttachmentError):
                chat_attachments.classify(source)

    def test_video_containers_stay_on_the_file_transcription_surface(self):
        with tempfile.TemporaryDirectory() as root:
            video = Path(root) / "meeting.mp4"
            video.write_bytes(b"container")
            with self.assertRaises(chat_attachments.AttachmentError):
                chat_attachments.classify(video)

    def test_media_part_contains_bounded_local_base64_only(self):
        with tempfile.TemporaryDirectory() as root:
            image = Path(root) / "diagram.png"
            image.write_bytes(b"PNG")
            item = chat_attachments.classify(image)
            part = chat_attachments.media_part(item)
            self.assertEqual(part["type"], "image_url")
            self.assertTrue(part["image_url"]["url"].startswith(
                "data:image/png;base64,"))

    def test_audio_media_part_uses_input_audio_without_transcription(self):
        with tempfile.TemporaryDirectory() as root:
            audio = Path(root) / "question.wav"
            audio.write_bytes(b"RIFF-audio")
            item = chat_attachments.classify(audio)
            part = chat_attachments.media_part(item)
            self.assertEqual(part["type"], "input_audio")
            self.assertEqual(part["input_audio"]["format"], "wav")
            self.assertTrue(part["input_audio"]["data"])

    def test_rejects_secret_paths_and_binary_files(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            secret = folder / ".env"
            binary = folder / "payload.bin"
            secret.write_text("TOKEN=do-not-read", encoding="utf-8")
            binary.write_bytes(b"\x00\x01\x02")

            with self.assertRaises(chat_attachments.AttachmentError):
                chat_attachments.classify(secret)
            with self.assertRaises(chat_attachments.AttachmentError):
                chat_attachments.classify(binary)

if __name__ == "__main__":
    unittest.main()
