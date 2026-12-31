"""No new browser connection while nothing can approve it, such as on a locked Mac."""
import asyncio
import unittest

from test_cdp_relay_hold import HeldRelayFixture
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

REASON = "The Mac is locked"


class BlockedTests(HeldRelayFixture):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.reason = None
        self.relay.blocked = lambda: self.reason

    async def discovery(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.relay.port)
        writer.write(f"GET /json/version HTTP/1.1\r\nHost: 127.0.0.1:{self.relay.port}\r\n\r\n".encode())
        await writer.drain()
        line = (await asyncio.wait_for(reader.readline(), 2)).decode().strip()
        writer.close()
        return line

    async def test_a_new_connection_is_refused_at_once_and_never_reaches_the_browser(self):
        self.reason = REASON
        self.assertEqual(await self.discovery(), f"HTTP/1.1 503 {REASON}")
        with self.assertRaises(InvalidStatus) as refused:
            await connect(self.url, proxy=None)
        self.assertEqual(refused.exception.response.reason_phrase, REASON)
        with self.assertRaisesRegex(RuntimeError, REASON):
            await self.relay.establish()
        self.assertEqual((self.chrome.connections, self.focus.calls), (0, 0))

    async def test_it_connects_again_once_unblocked(self):
        self.reason = REASON
        await self.discovery()
        self.reason = None
        self.assertEqual(await self.discovery(), "HTTP/1.1 200 OK")
        ws = await self.client()
        self.assertIn("result", await self.call(ws, "Test.echo"))

    async def test_a_held_connection_is_lent_but_no_second_one_is_opened(self):
        await self.relay.held.prime()
        self.reason = REASON
        self.assertEqual(await self.discovery(), "HTTP/1.1 200 OK")
        a = await self.client()
        self.assertIn("result", await self.call(a, "Test.echo"))
        self.assertEqual(await self.discovery(), f"HTTP/1.1 503 {REASON}")
        self.assertEqual(self.chrome.connections, 1)


if __name__ == "__main__":
    unittest.main()
