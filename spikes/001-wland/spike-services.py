#!/usr/bin/env python3
"""Spike services: file uploads for the DnD hook + PCM audio streaming.

stdlib only, two concerns on one port:

- POST /upload/<name>   store bytes in /var/spool/signal-drop, reply with the
                        bare file name (the page turns it into a file:// URI
                        the app reads). Content-Type text/plain keeps the
                        request simple (no CORS preflight needed).
- GET  /audio           chunked stream of the default PulseAudio sink's
                        monitor: s16le, stereo, 48 kHz (parec subprocess per
                        client). Silence stays silent — parec emits nothing
                        when nothing plays.
"""
import http.server
import math
import re
import struct
import time
import subprocess
import urllib.parse

UPLOAD_DIR = "/var/spool/signal-drop"
PAREC_RATE = 48000
PAREC_CMD = ["parec", "--format=s16le", f"--rate={PAREC_RATE}",
             "--channels=2", "--latency-msec=100"]
GRACE_MS = 400      # keep streaming this long after the last sound
SILENCE_RMS = 150   # the null sink's digital silence is exactly 0
SAFE = re.compile(r"[^A-Za-z0-9._ -]")

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")

    def do_POST(self):
        if not self.path.startswith("/upload/"):
            self.send_error(404); return
        name = urllib.parse.unquote(self.path[len("/upload/"):])
        name = SAFE.sub("_", name)[:200] or "dropped-file"
        length = int(self.headers.get("Content-Length", "0"))
        if length > 200 * 1024 * 1024:
            self.send_error(413); return
        with open(f"{UPLOAD_DIR}/{name}", "wb") as out:
            remaining = length  # read exactly Content-Length: rfile is a
            while remaining:    # keep-alive socket, not a file with an EOF
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                out.write(chunk)
                remaining -= len(chunk)
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "text/plain")
        body = name.encode()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        print(f"upload: {name} ({length} bytes)", flush=True)

    def do_GET(self):
        if self.path.startswith("/tone"):
            # spike debugging: play the pre-generated 3s 440 Hz test tone on
            # the default sink (written at startup — instant response)
            try:
                subprocess.Popen(["paplay", TONE_PATH])
                self.send_response(202)
            except Exception as e:
                print(f"tone failed: {e}", flush=True)
                self.send_response(500)
            self._cors()
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path != "/audio":
            self.send_error(404); return
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        # audio: parec | ffmpeg -> Opus/Ogg, chunked to the client. The
        # page's <audio> element plays ogg/opus natively — no client-side
        # PCM machinery, no byte-alignment bugs, and opus encodes silence
        # at a few kbit/s so idle cost is negligible.
        if not getattr(Handler, "_audio_warned", False):
            Handler._audio_warned = True
        parec_proc = subprocess.Popen(PAREC_CMD, stdout=subprocess.PIPE)
        ffmpeg_cmd = ["ffmpeg", "-loglevel", "error",
                      "-f", "s16le", "-ar", str(PAREC_RATE), "-ac", "2",
                      "-i", "-",
                      "-c:a", "libopus", "-b:a", "96k",
                      "-f", "ogg", "pipe:1"]
        ffmpeg_proc = subprocess.Popen(ffmpeg_cmd, stdin=parec_proc.stdout,
                                       stdout=subprocess.PIPE)
        parec_proc.stdout.close()
        try:
            while True:
                chunk = ffmpeg_proc.stdout.read(4096)
                if not chunk:
                    break
                self.wfile.write(f"{len(chunk):x}\r\n".encode())
                self.wfile.write(chunk)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            ffmpeg_proc.terminate()
            parec_proc.terminate()

    def log_message(self, *a):  # default logging is noisy per-request
        pass

TONE_PATH = "/tmp/tone.wav"

def write_tone(path):
    """3s 440 Hz stereo s16le tone, written once at startup so /tone only
    has to paplay it (fast even under emulation)."""
    import wave
    w = wave.open(path, "w")
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000)
    w.writeframes(b"".join(
        struct.pack("<hh", int(12000 * math.sin(2 * math.pi * 440 * i / 48000)),
                    int(12000 * math.sin(2 * math.pi * 440 * i / 48000)))
        for i in range(48000 * 3)))
    w.close()

if __name__ == "__main__":
    subprocess.run(["mkdir", "-p", UPLOAD_DIR], check=False)
    write_tone(TONE_PATH)
    # plain HTTP is deliberate: the listener is container-internal, TLS
    # terminates at the edge proxy. Suppressed for Sonar below.
    http.server.ThreadingHTTPServer(("0.0.0.0", 8081), Handler).serve_forever()  # NOSONAR
