"""Local HTTP tests, no bot credentials or real Telegram messages."""
import http.client
import json
import threading
import unittest
from unittest.mock import patch

import lead


class LeadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = lead.ThreadingHTTPServer(("127.0.0.1", 0), lead.Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        for state in (lead._tickets, lead._hits, lead._submissions):
            state.clear()
        self.now = 100
        self.addCleanup(patch.stopall)
        self.bot = patch.object(lead, "tg").start()
        self.output = patch.object(lead, "print", create=True).start()
        patch.object(lead, "time", wraps=lead.time).start().monotonic.side_effect = lambda: self.now
        self.data = dict(name="Тест", contact="school@example.org", consent=True,
                         message="Интересует демо", page="#svyaz")

    def request(self, method="POST", path="/lead", headers=None, **data):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=4)
        head = {"Origin": "https://planovo.pro", "Content-Type": "application/json",
                "X-Planovo-Form": "1", **(headers or {})}
        conn.request(method, path, json.dumps({**self.data, **data}, ensure_ascii=False).encode() if method == "POST" else None, head)
        res = conn.getresponse()
        result = res.status, json.loads(res.read())
        conn.close()
        return result

    def ticket(self, wait=2, headers=None):
        status, result = self.request("GET", "/lead/challenge", headers)
        self.assertEqual(status, 200)
        self.now += wait
        return result["token"]

    def submit(self, **data):
        return self.request(ticket=self.ticket(), **data)

    def test_source_privacy(self):
        status, data = self.submit(referrer="https://search.example.org/path?key=private",
                                   utm_source="ads", utm_medium="cpc", utm_campaign="winter",
                                   utm_content="private", website="")
        self.assertEqual(status, 200)
        text = self.bot.call_args.args[1]["text"]
        log = json.loads(self.output.call_args.args[0])
        self.assertIn(data["id"], text)
        self.assertEqual(log["id"], data["id"])
        for value in ["search.example.org", "ads", "winter", "cpc", "#svyaz"]:
            self.assertIn(value, text)
        self.assertNotIn("private", text)
        for value in ["private", "127.0.0.1", "school@", "Интересует", "Тест"]:
            self.assertNotIn(value, str(log))

    def test_no_referrer_and_arbitrary_page(self):
        self.submit(page="https://unrelated.example?token=private", referrer="broken",
                    utm_source="sensitive@site.com")
        text = self.bot.call_args.args[1]["text"]
        self.assertIn("источник не передан", text)
        self.assertNotIn("private", text)
        self.assertNotIn("sensitive", text)

    def test_templates(self):
        for message in ["Могу не ответить, если что, пишите в WhatsApp +70000000000",
                        "Если не отвечу напишите мне в ватсапп 70000000000"]:
            self.assertEqual(self.submit(message=message)[1]["error"], "details")
        self.bot.assert_not_called()
        self.assertEqual(self.submit(message=message, organization="Колледж")[0], 200)
        self.assertEqual(self.submit(message="Нужно расписание, пишите в WhatsApp")[0], 200)
        self.assertEqual(self.bot.call_count, 2)

    def test_invalid_requests(self):
        self.assertEqual(self.request()[0], 403)
        self.assertEqual(self.request(website="filled")[0], 200)
        self.assertEqual(self.submit(consent=False)[0], 400)
        self.assertEqual(self.submit(name="")[0], 400)
        self.assertEqual(self.submit(headers={"Origin": "https://other.example"})[0], 403)
        self.assertEqual(self.submit(headers={"Content-Type": "text/plain"})[0], 403)
        self.assertEqual(self.request("GET", "/lead/health"), (200, {"ok": True}))
        self.bot.assert_not_called()

    def test_time_and_reuse(self):
        for delay in (0, 1000):
            self.assertEqual(self.request(ticket=self.ticket(wait=delay))[0], 403)
        ticket = self.ticket()
        self.assertEqual(self.request(ticket=ticket)[0], 200)
        self.assertEqual(self.request(ticket=ticket)[0], 403)
        self.assertEqual(self.submit()[0], 200)
        self.assertEqual(self.bot.call_count, 1)
        self.now += 601
        self.assertEqual(self.submit()[0], 200)
        self.assertEqual(self.bot.call_count, 2)

    def test_binding_and_rate(self):
        self.assertEqual(self.submit(headers={"X-Forwarded-For": "192.0.2.10"})[0], 403)
        for i in range(6):
            proxy = {"X-Forwarded-For": f"192.0.2.{i}, 192.0.2.11"}
            code, _ = self.request(ticket=self.ticket(headers=proxy), headers=proxy, name=str(i))
            self.assertEqual(code, 200 if i < 5 else 429)
        self.assertEqual(self.bot.call_count, 5)

    def test_failed_delivery_can_retry(self):
        self.bot.side_effect = [RuntimeError("telegram"), {}]
        self.assertEqual(self.submit()[0], 502)
        self.assertEqual(self.submit()[0], 200)

    def test_simultaneous_submission(self):
        started, release = threading.Event(), threading.Event()

        def delayed(*args, **kwargs):
            started.set()
            release.wait(3)
        self.bot.side_effect = delayed
        first = self.ticket()
        second = self.ticket()
        replies = []
        worker = threading.Thread(target=lambda: replies.append(self.request(ticket=first)))
        worker.start()
        try:
            self.assertTrue(started.wait(2))
            self.assertEqual(self.request(ticket=second)[0], 409)
        finally:
            release.set()
            worker.join(4)
        self.assertEqual(replies[0][0], 200)
        self.assertEqual(self.bot.call_count, 1)

    def test_long_message(self):
        self.assertEqual(self.submit(message="😀" * 3000)[0], 200)
        text = self.bot.call_args.args[1]["text"]
        self.assertLessEqual(len(text.encode("utf-16-le")), 8192)
        self.assertIn("Заявка №", text)


if __name__ == "__main__":
    unittest.main()
