import hashlib
import os
from dataclasses import dataclass
from email.utils import formatdate
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse
from xml.sax.saxutils import escape, quoteattr

PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://demo-indexer:8000")
PORT = int(os.environ.get("PORT", "8000"))
CLIP = Path(__file__).with_name("clip.mkv")
FILE_NAME = "Night of the Living Dead (1968).mkv"
PIECE_LENGTH = 16384
Bencodable = int | str | bytes | list["Bencodable"] | dict[str, "Bencodable"]


@dataclass(frozen=True)
class Release:
    title: str
    size: int
    seeders: int
    leechers: int


RELEASES = (
    Release("Night of the Living Dead 1968 1080p BluRay x264 AAC", 7_301_444_403, 87, 6),
    Release("Night of the Living Dead 1968 720p WEB-DL AAC", 2_791_728_742, 41, 3),
    Release("Night of the Living Dead 1968 480p DVDRip", 734_003_200, 12, 1),
)
CAPS = """<?xml version="1.0" encoding="UTF-8"?>
<caps>
  <server title="Demo Indexer"/>
  <limits max="100" default="100"/>
  <searching>
    <search available="yes" supportedParams="q"/>
    <tv-search available="yes" supportedParams="q,season,ep"/>
    <movie-search available="yes" supportedParams="q"/>
  </searching>
  <categories>
    <category id="2000" name="Movies"/>
    <category id="5000" name="TV"/>
  </categories>
</caps>
"""


def bencode(value: Bencodable) -> bytes:
    if isinstance(value, int):
        return b"i%de" % value
    if isinstance(value, str):
        value = value.encode()
    if isinstance(value, bytes):
        return b"%d:%s" % (len(value), value)
    if isinstance(value, list):
        return b"l" + b"".join(bencode(item) for item in value) + b"e"
    return b"d" + b"".join(bencode(key) + bencode(value[key]) for key in sorted(value)) + b"e"


def make_torrent(clip: bytes) -> bytes:
    pieces = b"".join(hashlib.sha1(clip[i : i + PIECE_LENGTH]).digest() for i in range(0, len(clip), PIECE_LENGTH))  # noqa: S324 - BitTorrent v1 pieces are SHA-1
    info: dict[str, Bencodable] = {
        "length": len(clip),
        "name": FILE_NAME,
        "piece length": PIECE_LENGTH,
        "pieces": pieces,
    }
    return bencode({"info": info, "url-list": [f"{PUBLIC_URL}/files/{quote(FILE_NAME)}"]})


def matches(release: Release, query: str) -> bool:
    title = release.title.lower()
    return all(word in title for word in query.lower().split())


def feed(query: str) -> str:
    link = f"{PUBLIC_URL}/torrent"
    items = "".join(
        f"""
    <item>
      <title>{escape(release.title)}</title>
      <guid>{escape(f"{PUBLIC_URL}/release/{number}")}</guid>
      <link>{escape(link)}</link>
      <comments>{escape(f"{PUBLIC_URL}/release/{number}")}</comments>
      <pubDate>{formatdate(0, usegmt=True)}</pubDate>
      <size>{release.size}</size>
      <enclosure url={quoteattr(link)} length="{release.size}" type="application/x-bittorrent"/>
      <torznab:attr name="category" value="2000"/>
      <torznab:attr name="size" value="{release.size}"/>
      <torznab:attr name="seeders" value="{release.seeders}"/>
      <torznab:attr name="peers" value="{release.seeders + release.leechers}"/>
    </item>"""
        for number, release in enumerate(RELEASES, start=1)
        if matches(release, query)
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:torznab="http://torznab.com/schemas/2015/feed">
  <channel>
    <title>Demo Indexer</title>{items}
  </channel>
</rss>
"""


class Handler(BaseHTTPRequestHandler):
    clip = CLIP.read_bytes()
    torrent = make_torrent(clip)

    def do_GET(self) -> None:
        url = urlparse(self.path)
        params = parse_qs(url.query)
        if url.path == "/api" and params.get("t") == ["caps"]:
            self._send(CAPS.encode(), "application/xml")
        elif url.path == "/api":
            self._send(feed(params.get("q", [""])[0]).encode(), "application/rss+xml")
        elif url.path == "/torrent":
            self._send(self.torrent, "application/x-bittorrent")
        elif url.path == f"/files/{quote(FILE_NAME)}":
            self._send_file()
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def _send(self, body: bytes, content_type: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self) -> None:
        ranges = self.headers.get("Range", "")
        if not ranges.startswith("bytes="):
            self._send(self.clip, "video/x-matroska")
            return
        start, _, end = ranges.removeprefix("bytes=").partition("-")
        first = int(start)
        last = int(end) if end else len(self.clip) - 1
        body = self.clip[first : last + 1]
        self.send_response(HTTPStatus.PARTIAL_CONTENT)
        self.send_header("Content-Type", "video/x-matroska")
        self.send_header("Content-Range", f"bytes {first}-{last}/{len(self.clip)}")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("", PORT), Handler).serve_forever()
