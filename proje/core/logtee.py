"""stdout/stderr'i hem konsola hem log dosyasına yazar (MCP istemcisi logs/latest.log'u okuyabilsin)."""
import os
import sys


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            try:
                st.write(s)
                st.flush()
            except Exception:
                pass
        return len(s)

    def flush(self):
        for st in self.streams:
            try:
                st.flush()
            except Exception:
                pass

    def isatty(self):
        return bool(getattr(self.streams[0], "isatty", lambda: False)())


def install_log_tee(path: str) -> None:
    """Her çalıştırmada `path` dosyasını sıfırlayıp stdout/stderr'i oraya da yönlendirir."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    log = open(path, "w", encoding="utf-8", errors="replace")
    sys.stdout = Tee(sys.__stdout__, log)
    sys.stderr = Tee(sys.__stderr__, log)
