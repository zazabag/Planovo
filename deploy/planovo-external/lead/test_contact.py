import threading
import unittest
from http.client import HTTPConnection
from unittest.mock import patch

import lead


class ContactTest(unittest.TestCase):
    def test_retired_form(self):
        with lead.ThreadingHTTPServer(("127.0.0.1", 0), lead.Handler) as server, patch.object(lead, "tg") as send:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                for method, path, status in [
                    ("POST", "/lead", 410), ("POST", "/lead/", 410),
                    ("GET", "/lead/challenge", 404), ("GET", "/lead/health", 200),
                ]:
                    conn = HTTPConnection(*server.server_address, timeout=3)
                    try:
                        conn.request(method, path)
                        self.assertEqual(conn.getresponse().status, status)
                    finally:
                        conn.close()
                send.assert_not_called()
            finally:
                server.shutdown()

    def test_telegram_reply(self):
        with patch.object(lead, "THREADS", {}), patch.object(lead, "save_threads"), patch.object(lead, "tg") as send:
            send.return_value = {"message_id": 41}
            lead.handle_private({"chat": {"id": 10}, "from": {}, "message_id": 9, "text": "test"})
            lead.handle_group({"reply_to_message": {"message_id": 41}, "message_id": 42})
            send.assert_called_with("copyMessage", {"chat_id": 10, "from_chat_id": lead.CHAT_ID, "message_id": 42})
