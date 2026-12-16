"""Automated tests for document extraction, chunking, upload, deduplication, and deletion."""
from pathlib import Path
import tempfile
from unittest.mock import patch

import docx
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
import pymupdf

from documents.models import Document
from documents.services.chunker import chunk_segments, count_tokens
from documents.services.extractor import DocumentExtractionError, ExtractedSegment, extract_text
from rag.vector_store import get_collection, reset_cached_client

User = get_user_model()


def _fake_embed_texts(texts, model=None, batch_size=None):
    """Deterministic unit-like embedding vectors for offline tests."""
    vectors = []
    for idx, text in enumerate(texts):
        seed = float((sum(ord(c) for c in text[:40]) % 50) + 1)
        vectors.append([seed / 100.0, 0.5, (idx + 1) / 10.0, 0.25])
    return vectors


class DocumentExtractionTests(TestCase):
    def test_extract_txt_and_reject_empty_or_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            txt_path = Path(tmp) / "notes.txt"
            txt_path.write_text("First line.\n\n\nSecond   line.", encoding="utf-8")
            result = extract_text(txt_path, "txt")
            self.assertEqual(result.file_type, "txt")
            self.assertIsNone(result.page_count)
            self.assertEqual(len(result.segments), 1)
            self.assertEqual(result.segments[0].page_number, 0)
            self.assertEqual(result.segments[0].text, "First line.\n\nSecond line.")

            empty_path = Path(tmp) / "empty.txt"
            empty_path.write_text("   \n  ", encoding="utf-8")
            with self.assertRaises(DocumentExtractionError):
                extract_text(empty_path, "txt")

            bin_path = Path(tmp) / "binary.txt"
            bin_path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00")
            with self.assertRaises(DocumentExtractionError):
                extract_text(bin_path, "txt")

    def test_extract_pdf_preserves_page_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "sample.pdf"
            pdf = pymupdf.open()
            p1 = pdf.new_page()
            p1.insert_text((72, 72), "Page one architecture overview.")
            p2 = pdf.new_page()
            p2.insert_text((72, 72), "Page two deployment checklist.")
            pdf.save(str(pdf_path))
            pdf.close()

            result = extract_text(pdf_path, "pdf")
            self.assertEqual(result.file_type, "pdf")
            self.assertEqual(result.page_count, 2)
            self.assertEqual(len(result.segments), 2)
            self.assertEqual(result.segments[0].page_number, 1)
            self.assertIn("architecture overview", result.segments[0].text)
            self.assertEqual(result.segments[1].page_number, 2)
            self.assertIn("deployment checklist", result.segments[1].text)

    def test_extract_docx_paragraphs_and_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            docx_path = Path(tmp) / "policy.docx"
            word_doc = docx.Document()
            word_doc.add_paragraph("Remote work policy summary.")
            table = word_doc.add_table(rows=2, cols=2)
            table.cell(0, 0).text = "Role"
            table.cell(0, 1).text = "Days"
            table.cell(1, 0).text = "Engineer"
            table.cell(1, 1).text = "3"
            word_doc.save(str(docx_path))

            result = extract_text(docx_path, "docx")
            self.assertEqual(result.file_type, "docx")
            merged = "\n".join(seg.text for seg in result.segments)
            self.assertIn("Remote work policy summary.", merged)
            self.assertIn("Engineer | 3", merged)


class ChunkerTests(TestCase):
    def test_chunking_with_overlap_and_page_metadata(self):
        sentences = [f"Sentence number {i} contains project telemetry details." for i in range(40)]
        seg1 = ExtractedSegment(page_number=1, text=" ".join(sentences[:20]))
        seg2 = ExtractedSegment(page_number=2, text=" ".join(sentences[20:]))

        chunks = chunk_segments([seg1, seg2], chunk_size=120, chunk_overlap=30)
        self.assertGreater(len(chunks), 2)
        self.assertEqual([c.chunk_index for c in chunks], list(range(len(chunks))))
        for chunk in chunks:
            self.assertGreater(chunk.token_count, 0)
            self.assertLessEqual(chunk.token_count, 130)
            self.assertGreaterEqual(chunk.page_number, 1)

        # Verify overlap exists between adjacent chunks
        overlap_words = set(chunks[0].text.split()) & set(chunks[1].text.split())
        self.assertTrue(len(overlap_words) >= 3)

    def test_oversized_paragraph_splits_cleanly(self):
        long_text = " ".join(["tokenword"] * 500)
        chunks = chunk_segments([ExtractedSegment(page_number=1, text=long_text)], chunk_size=100, chunk_overlap=20)
        self.assertGreater(len(chunks), 3)
        for chunk in chunks:
            self.assertLessEqual(count_tokens(chunk.text), 115)


class DocumentAPITests(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.media_dir = Path(self.temp_dir.name) / "media"
        self.chroma_dir = Path(self.temp_dir.name) / "chroma_db"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self.chroma_dir.mkdir(parents=True, exist_ok=True)
        reset_cached_client()
        self.override = override_settings(
            MEDIA_ROOT=self.media_dir,
            CHROMA_PERSIST_DIRECTORY=str(self.chroma_dir),
            COHERE_API_KEY="test-cohere-key",
            GROQ_API_KEY="test-groq-key",
        )
        self.override.enable()
        self.user_a = User.objects.create_user(username="alice", password="Password123!")
        self.user_b = User.objects.create_user(username="bob", password="Password123!")
        self.client = Client()
        self.client.force_login(self.user_a)

    def tearDown(self):
        reset_cached_client()
        self.override.disable()
        self.temp_dir.cleanup()

    def test_dashboard_loads_without_leaking_keys(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertIn("DocuMind", html)
        self.assertNotIn("test-cohere-key", html)
        self.assertNotIn("test-groq-key", html)

    @patch("documents.services.ingestion.embed_texts", side_effect=_fake_embed_texts)
    def test_upload_deduplicate_and_delete_cleans_vectors(self, mock_embed):
        uploaded = SimpleUploadedFile(
            "handbook.txt",
            b"DocuMind uses Cohere embeddings and ChromaDB for vector search.",
            content_type="text/plain",
        )
        resp = self.client.post("/api/documents/upload/", {"files": [uploaded]})
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertTrue(data["results"][0]["ok"])
        doc_id = data["results"][0]["document"]["id"]
        self.assertEqual(Document.objects.count(), 1)
        self.assertEqual(mock_embed.call_count, 1)

        collection = get_collection(user_id=self.user_a.id)
        self.assertGreater(collection.count(), 0)

        # Uploading identical content for the same user skips duplicate embedding
        duplicate = SimpleUploadedFile(
            "handbook_copy.txt",
            b"DocuMind uses Cohere embeddings and ChromaDB for vector search.",
            content_type="text/plain",
        )
        dup_resp = self.client.post("/api/documents/upload/", {"files": [duplicate]})
        self.assertEqual(dup_resp.status_code, 201)
        self.assertTrue(dup_resp.json()["results"][0]["skipped_duplicate"])
        self.assertEqual(mock_embed.call_count, 1)
        self.assertEqual(Document.objects.filter(owner=self.user_a).count(), 1)

        # Delete document and verify ChromaDB + SQLite + disk cleanup
        del_resp = self.client.delete(f"/api/documents/{doc_id}/")
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(Document.objects.filter(owner=self.user_a).count(), 0)
        self.assertEqual(collection.count(), 0)

    @patch("documents.services.ingestion.embed_texts", side_effect=_fake_embed_texts)
    def test_cross_user_document_isolation(self, mock_embed):
        file_bytes = b"Confidential notes belonging only to Alice."
        up_a = self.client.post(
            "/api/documents/upload/",
            {"files": [SimpleUploadedFile("alice_only.txt", file_bytes, content_type="text/plain")]},
        )
        self.assertEqual(up_a.status_code, 201)
        alice_doc_id = up_a.json()["results"][0]["document"]["id"]

        # Switch to Bob
        bob_client = Client()
        bob_client.force_login(self.user_b)

        # Bob cannot see Alice's document in API or dashboard
        bob_list = bob_client.get("/api/documents/").json()
        self.assertEqual(bob_list["documents"], [])
        self.assertEqual(bob_list["stats"]["total_documents"], 0)
        self.assertNotIn("alice_only.txt", bob_client.get("/").content.decode("utf-8"))

        # Bob cannot delete or reindex Alice's document
        self.assertEqual(bob_client.delete(f"/api/documents/{alice_doc_id}/").status_code, 404)
        self.assertEqual(bob_client.post(f"/api/documents/{alice_doc_id}/reindex/").status_code, 404)

        # Uploading identical content as Bob creates Bob's own isolated document & vectors
        up_b = bob_client.post(
            "/api/documents/upload/",
            {"files": [SimpleUploadedFile("bob_copy.txt", file_bytes, content_type="text/plain")]},
        )
        self.assertEqual(up_b.status_code, 201)
        self.assertFalse(up_b.json()["results"][0]["skipped_duplicate"])
        bob_doc_id = up_b.json()["results"][0]["document"]["id"]
        self.assertNotEqual(alice_doc_id, bob_doc_id)
        self.assertEqual(get_collection(user_id=self.user_a.id).count(), 1)
        self.assertEqual(get_collection(user_id=self.user_b.id).count(), 1)

    def test_reject_unsupported_extension_and_empty_file(self):
        bad_ext = SimpleUploadedFile("script.exe", b"binary", content_type="application/octet-stream")
        resp = self.client.post("/api/documents/upload/", {"files": [bad_ext]})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Unsupported file type", resp.json()["error"])

        empty_txt = SimpleUploadedFile("empty.txt", b"", content_type="text/plain")
        resp2 = self.client.post("/api/documents/upload/", {"files": [empty_txt]})
        self.assertEqual(resp2.status_code, 400)
        self.assertIn("empty", resp2.json()["error"].lower())
