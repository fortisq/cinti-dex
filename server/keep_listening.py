"""Windows: one caller who hangs up while connecting must not end the server.

Python's event loop for Windows closes the LISTENING socket when a single accept fails (asyncio/proactor_events.py,
"Accept failed on a socket"). The process then lives on, but nobody answers on the port until the watchdog restarts it.
It happened to the live DEX on 2026-12-10 and on 2026-12-23. Here a failed accept that is the caller's fault is
simply asked for again. Every other failure goes the old way."""
import asyncio
import logging
import sys

log = logging.getLogger("uvicorn.error")
# the caller was gone: network name no longer available, connection aborted (twice), reset, not connected any more
GONE = {64, 1236, 10053, 10054, 10057}
# So many failures without one good caller may be a fault of this PC that never ends: then a short breath now and then,
# at most 500 a second. Not longer: those who hung up still wait in the queue, and the next good caller stands behind them.
IN_A_ROW = 200
BREATH = (25, 0.05)


class _Accept(asyncio.Future):
    """What the event loop holds. Cancelling it cancels the accept that is really waiting."""
    inner = None

    def cancel(self, msg=None):
        if self.inner is not None:
            self.inner.cancel()
        return super().cancel(msg=msg)


def _patient(plain):
    def accept(self, listener):
        outer, failed = _Accept(loop=self._loop), 0

        def ask():
            if outer.done():
                return
            try:
                outer.inner = plain(self, listener)
            except Exception as exc:
                outer.set_exception(exc)
                return
            outer.inner.add_done_callback(answer)

        def answer(inner):
            nonlocal failed
            if outer.done():
                if not inner.cancelled() and inner.exception() is None:
                    inner.result()[0].close()
                return
            if inner.cancelled():
                outer.cancel()
                return
            exc = inner.exception()
            if exc is None:
                outer.set_result(inner.result())
            elif getattr(exc, "winerror", None) in GONE and listener.fileno() != -1:
                failed += 1
                if failed == 1:
                    log.info("a caller hung up while connecting (%s); still listening", exc.winerror)
                if failed < IN_A_ROW or failed % BREATH[0]:
                    ask()
                else:
                    self._loop.call_later(BREATH[1], ask)
            else:
                outer.set_exception(exc)

        ask()
        return outer

    accept.keeps_listening = True
    return accept


def install():
    """Call before the server opens its port. Does nothing on other systems, and nothing the second time."""
    if sys.platform != "win32":
        return False
    from asyncio import windows_events
    plain = windows_events.IocpProactor.accept
    if not getattr(plain, "keeps_listening", False):
        windows_events.IocpProactor.accept = _patient(plain)
    return True
