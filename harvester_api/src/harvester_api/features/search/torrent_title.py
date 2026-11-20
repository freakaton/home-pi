import re

from harvester_api.domain.torrents import TorrentMeta

_RES_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b2160p\b|\b4k\b|\buhd\b", re.IGNORECASE), "2160p"),
    (re.compile(r"\b1080[pi]\b", re.IGNORECASE), "1080p"),
    (re.compile(r"\b720p\b", re.IGNORECASE), "720p"),
    (re.compile(r"\b480p\b|\b576[pi]\b", re.IGNORECASE), "480p"),
    (re.compile(r"\b(?:dvdrip|dvd5|dvd9|dvd|sd|vhs|vhsrip|tvrip|satrip)\b", re.IGNORECASE), "SD"),
]

_AUDIO_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?<![A-Za-z])true[-. ]?hd(?![A-Za-z])", re.IGNORECASE), "TrueHD"),
    (re.compile(r"(?<![A-Za-z])atmos(?![A-Za-z])", re.IGNORECASE), "Atmos"),
    (
        re.compile(r"(?<![A-Za-z])dts[-. ]?(?:hd(?:[-. ]?ma)?|x)(?![A-Za-z0-9])", re.IGNORECASE),
        "DTS-HD",
    ),
    (re.compile(r"(?<![A-Za-z])dts(?![A-Za-z])", re.IGNORECASE), "DTS"),
    (
        re.compile(r"(?<![A-Za-z])(?:e[-. ]?ac[-. ]?3|eac3|ddp|dd\+)(?![A-Za-z])", re.IGNORECASE),
        "EAC3",
    ),
    (re.compile(r"(?<![A-Za-z])(?:ac[-. ]?3|dd)(?![A-Za-z])", re.IGNORECASE), "AC3"),
    (re.compile(r"(?<![A-Za-z])flac(?![A-Za-z])", re.IGNORECASE), "FLAC"),
    (re.compile(r"(?<![A-Za-z])aac(?![A-Za-z])", re.IGNORECASE), "AAC"),
    (re.compile(r"(?<![A-Za-z])opus(?![A-Za-z])", re.IGNORECASE), "Opus"),
]

_CHANNEL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?<!\d\.)(?<!\d)7[.\- ]1(?!\d)"), "7.1"),
    (re.compile(r"(?<!\d\.)(?<!\d)5[.\- ]1(?!\d)"), "5.1"),
    (re.compile(r"(?<!\d\.)(?<!\d)2[.\- ]0(?!\d)"), "2.0"),
]

_AUDIO_ORDER: dict[str, int] = {
    "TrueHD": 0,
    "Atmos": 1,
    "DTS-HD": 2,
    "DTS": 3,
    "EAC3": 4,
    "AC3": 5,
    "FLAC": 6,
    "AAC": 7,
    "Opus": 8,
    "7.1": 9,
    "5.1": 10,
    "2.0": 11,
}

# fmt: off
_LANG_MAP: dict[str, str] = {
    "RU": "RU", "RUS": "RU",
    "EN": "EN", "ENG": "EN",
    "UA": "UA", "UKR": "UA",
    "FR": "FR", "FRE": "FR", "FRA": "FR",
    "DE": "DE", "GER": "DE", "DEU": "DE",
    "ES": "ES", "SPA": "ES",
    "IT": "IT", "ITA": "IT",
    "JA": "JA", "JAP": "JA", "JPN": "JA",
    "KO": "KO", "KOR": "KO",
    "ZH": "ZH", "CHI": "ZH", "CHS": "ZH", "CHT": "ZH",
    "PT": "PT", "POR": "PT",
    "PL": "PL", "POL": "PL",
    "NL": "NL", "DUT": "NL", "NLD": "NL",
    "TR": "TR", "TUR": "TR",
    "AR": "AR", "ARA": "AR",
    "SV": "SV", "SWE": "SV",
    "DA": "DA", "DAN": "DA",
    "NO": "NO", "NOR": "NO",
    "FI": "FI", "FIN": "FI",
    "CZ": "CZ", "CZE": "CZ", "CES": "CZ",
    "HU": "HU", "HUN": "HU",
    "RO": "RO", "RON": "RO", "RUM": "RO",
    "HE": "HE", "HEB": "HE",
    "HI": "HI", "HIN": "HI",
    "EL": "EL", "GRE": "EL",
    "BG": "BG", "BUL": "BG",
    "SR": "SR", "SRP": "SR",
    "HR": "HR", "HRV": "HR",
    "SK": "SK", "SLK": "SK", "SLO": "SK",
    "TH": "TH", "THA": "TH",
    "VI": "VI", "VIE": "VI",
    "ID": "ID", "IND": "ID",
}
# fmt: on

_SUB_MARKER = re.compile(r"\bsub(?:s|titles?)?\b", re.IGNORECASE)
_VOST = re.compile(r"\bvost([a-z]{2,3})\b", re.IGNORECASE)
_LANG_TOKEN = re.compile(r"\b[A-Za-z]{2,3}\b")


def _extract_resolution(name: str) -> str:
    for pattern, label in _RES_PATTERNS:
        if pattern.search(name):
            return label
    return ""


def _extract_audio(name: str) -> list[str]:
    found: set[str] = set()
    working = name
    for pattern, label in _AUDIO_PATTERNS:
        new_working, count = pattern.subn(" ", working)
        if count:
            found.add(label)
            working = new_working
    for pattern, label in _CHANNEL_PATTERNS:
        if pattern.search(working):
            found.add(label)
    return sorted(found, key=lambda x: _AUDIO_ORDER.get(x, 99))


def _extract_subtitles(name: str) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()

    for m in _VOST.finditer(name):
        code = _LANG_MAP.get(m.group(1).upper())
        if code and code not in seen:
            seen.add(code)
            out.append(code)

    for m in _SUB_MARKER.finditer(name):
        start = max(0, m.start() - 40)
        end = min(len(name), m.end() + 40)
        window = name[start:end]
        for tok_match in _LANG_TOKEN.finditer(window):
            tok = tok_match.group(0).upper()
            if tok in {"SUB", "SUBS"}:
                continue
            code = _LANG_MAP.get(tok)
            if code and code not in seen:
                seen.add(code)
                out.append(code)

    return out


def parse_torrent_title(title: str) -> TorrentMeta:
    return TorrentMeta(
        resolution=_extract_resolution(title),
        audio_tracks=_extract_audio(title),
        subtitle_tracks=_extract_subtitles(title),
    )
