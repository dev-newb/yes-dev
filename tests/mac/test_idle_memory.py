"""Exercise the Cocoa calls shared by long-running helpers without a browser."""
import gc
import sys
import tracemalloc
import unittest


@unittest.skipUnless(sys.platform == "darwin", "requires Cocoa")
class IdleMemoryTests(unittest.TestCase):
    def test_repeated_pool_and_array_calls_release_python_allocations(self):
        import objc
        from Foundation import NSArray

        items = NSArray.arrayWithObject_("window")

        def poll():
            with objc.autorelease_pool():
                len(items)

        for _ in range(100):
            poll()
        gc.collect()
        already_tracing = tracemalloc.is_tracing()
        if not already_tracing:
            tracemalloc.start()
        try:
            before = tracemalloc.get_traced_memory()[0]
            for _ in range(5000):
                poll()
            gc.collect()
            growth = tracemalloc.get_traced_memory()[0] - before
        finally:
            if not already_tracing:
                tracemalloc.stop()

        # Allow interpreter noise while catching even one 38-byte leak per poll.
        self.assertLess(growth, 64 * 1024, f"PyObjC {objc.__version__}")


if __name__ == "__main__":
    unittest.main()
