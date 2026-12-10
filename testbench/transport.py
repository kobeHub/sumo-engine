"""Transport of the interface: one TCP connection, one JSON object per line, UTF-8 (INTERFACE.md, Section 2).

The test bench listens; our system connects. Every line sent is also appended to a log, so that check 3
can scan everything that crossed to our system and check 6 can sum the observations.
"""
import json
import socket

from .common import dumps


class Link:
    def __init__(self, host, port, log_to_system, log_from_system):
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind((host, port))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        self.out_log = open(log_to_system, "w", encoding="utf-8")
        self.in_log = open(log_from_system, "w", encoding="utf-8")
        self.conn = None

    def accept(self, timeout_s=60):
        self.srv.settimeout(timeout_s)
        self.conn, _ = self.srv.accept()
        self.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.conn.settimeout(None)
        self.rf = self.conn.makefile("r", encoding="utf-8", newline="\n")
        self.wf = self.conn.makefile("w", encoding="utf-8", newline="\n")

    def send(self, msg):
        line = dumps(msg)
        self.out_log.write(line + "\n")
        self.wf.write(line + "\n")
        self.wf.flush()

    def recv(self):
        line = self.rf.readline()
        if not line:
            raise ConnectionError("our system closed the connection")
        self.in_log.write(line if line.endswith("\n") else line + "\n")
        return json.loads(line)

    def close(self):
        for f in (self.out_log, self.in_log):
            f.close()
        try:
            self.conn.close()
        finally:
            self.srv.close()
