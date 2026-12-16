"""End-to-end integration tests for chat endpoints, RAG filtering, and error handling."""
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

from chat.models import ChatMessage, ChatSession
from rag.vector_store import reset_cached_client

User = get_user_model()


def _keyword_embed_texts(texts, model=None, batch_size=None):
    """Embed texts into topic axes so cosine search distinguishes documents cleanly."""
    vectors = []
    for text in texts:
        lower = text.lower()
        v0 = 1.0 if "cohere" in lower or "embedding" in lower else 0.05
        v1 = 1.0 if "groq" in lower or "llama" in lower else 0.05
        v2 = 0.2
        vectors.append([v0, v1, v2])
    return vectors


def _keyword_embed_query(question, model=None):
    return _keyword_embed_texts([question])[0]


class ChatEndToEndTests(TestCase):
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
            GROQ_MODEL="openai/gpt-oss-20b",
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

    def test_chat_page_renders_and_rejects_empty_question(self):
        resp = self.client.get("/chat/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Document Scope", resp.content.decode("utf-8"))

        empty_resp = self.client.post(
            "/api/chat/ask/",
            data=json.dumps({"question": "   "}),
            content_type="application/json",
        )
        self.assertEqual(empty_resp.status_code, 400)
        self.assertIn("non-empty", empty_resp.json()["error"].lower())

    @patch("rag.pipeline.generate_rag_answer", return_value=("Cohere embed-v4.0 uses 1024 dimensions [Source 1].", "openai/gpt-oss-20b"))
    @patch("rag.retriever.embed_query", side_effect=_keyword_embed_query)
    @patch("documents.services.ingestion.embed_texts", side_effect=_keyword_embed_texts)
    def test_full_upload_filter_ask_and_reset_workflow(self, mock_embed, mock_query, mock_gen):
        doc1 = SimpleUploadedFile(
            "embeddings.txt",
            b"Cohere embedding model embed-v4.0 produces semantic vectors.",
            content_type="text/plain",
        )
        doc2 = SimpleUploadedFile(
            "llm.txt",
            b"Groq serves fast Llama inference for RAG answers.",
            content_type="text/plain",
        )
        up_resp = self.client.post("/api/documents/upload/", {"files": [doc1, doc2]})
        self.assertEqual(up_resp.status_code, 201)
        results = up_resp.json()["results"]
        doc1_id = results[0]["document"]["id"]
        doc2_id = results[1]["document"]["id"]

        # Ask filtered specifically to doc2 even though question mentions embeddings
        ask_resp = self.client.post(
            "/api/chat/ask/",
            data=json.dumps({
                "question": "What does the document say about Cohere embeddings?",
                "document_ids": [doc2_id],
            }),
            content_type="application/json",
        )
        self.assertEqual(ask_resp.status_code, 200)
        ask_data = ask_resp.json()
        sources = ask_data["assistant_message"]["sources"]
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["document_id"], doc2_id)
        self.assertEqual(sources[0]["filename"], "llm.txt")
        self.assertNotEqual(sources[0]["document_id"], doc1_id)
        self.assertEqual(ChatMessage.objects.count(), 2)

        # Reset chat history
        reset_resp = self.client.post("/api/chat/reset/")
        self.assertEqual(reset_resp.status_code, 200)
        self.assertEqual(ChatSession.objects.count(), 1)
        self.assertEqual(ChatMessage.objects.count(), 0)

    @override_settings(COHERE_API_KEY="", GROQ_API_KEY="")
    def test_ask_without_api_keys_returns_clean_503(self):
        # Create an indexed document row directly so validation passes to pipeline config check
        from documents.models import Document

        Document.objects.create(
            owner=self.user_a,
            original_filename="seeded.txt",
            file_type="txt",
            file_size=100,
            file_hash="abc123",
            status=Document.Status.INDEXED,
            chunk_count=1,
        )
        resp = self.client.post(
            "/api/chat/ask/",
            data=json.dumps({"question": "What is in seeded.txt?"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 503)
        self.assertIn("COHERE_API_KEY", resp.json()["error"])

    @patch("rag.pipeline.generate_rag_answer", return_value=("Grounded user answer [Source 1].", "openai/gpt-oss-20b"))
    @patch("rag.retriever.embed_query", side_effect=_keyword_embed_query)
    @patch("documents.services.ingestion.embed_texts", side_effect=_keyword_embed_texts)
    def test_multi_user_rag_and_chat_history_isolation(self, mock_embed, mock_query, mock_gen):
        # Alice uploads a Cohere/embedding doc and asks a question
        up_a = self.client.post(
            "/api/documents/upload/",
            {"files": [SimpleUploadedFile("alice_secret.txt", b"Cohere embedding secrets for Alice.", content_type="text/plain")]},
        )
        alice_doc_id = up_a.json()["results"][0]["document"]["id"]
        ask_a = self.client.post(
            "/api/chat/ask/",
            data=json.dumps({"question": "What does Alice have?"}),
            content_type="application/json",
        )
        self.assertEqual(ask_a.status_code, 200)
        self.assertEqual(ask_a.json()["assistant_message"]["sources"][0]["filename"], "alice_secret.txt")

        # Bob logs in and uploads a Groq doc
        bob_client = Client()
        bob_client.force_login(self.user_b)
        up_b = bob_client.post(
            "/api/documents/upload/",
            {"files": [SimpleUploadedFile("bob_notes.txt", b"Groq llama notes for Bob.", content_type="text/plain")]},
        )
        self.assertEqual(up_b.status_code, 201)

        # Bob cannot filter to Alice's document ID
        cross_resp = bob_client.post(
            "/api/chat/ask/",
            data=json.dumps({"question": "Tell me about Alice", "document_ids": [alice_doc_id]}),
            content_type="application/json",
        )
        self.assertEqual(cross_resp.status_code, 400)

        # Bob querying "all documents" only retrieves Bob's chunks, never Alice's
        ask_b = bob_client.post(
            "/api/chat/ask/",
            data=json.dumps({"question": "What about Cohere embedding?"}),
            content_type="application/json",
        )
        self.assertEqual(ask_b.status_code, 200)
        bob_sources = ask_b.json()["assistant_message"]["sources"]
        self.assertEqual(len(bob_sources), 1)
        self.assertEqual(bob_sources[0]["filename"], "bob_notes.txt")

        # Resetting Bob's chat does NOT delete Alice's chat messages
        bob_client.post("/api/chat/reset/")
        self.assertEqual(ChatMessage.objects.filter(session__owner=self.user_a).count(), 2)
        self.assertEqual(ChatMessage.objects.filter(session__owner=self.user_b).count(), 0)
