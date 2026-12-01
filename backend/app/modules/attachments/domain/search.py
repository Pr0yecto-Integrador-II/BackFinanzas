import re
import unicodedata
from dataclasses import dataclass

from app.modules.attachments.domain.errors import InvalidSearchQueryError
from app.modules.attachments.domain.vocabulary import TERM_TO_TAGS

MAX_SEARCH_TEXT = 4000  # tope del texto indexado por foto
MAX_QUERY_LENGTH = 100
MAX_QUERY_TOKENS = 8
MIN_TOKEN_LENGTH = 2
SEARCH_LIMIT = 50

_NOT_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize_text(raw: str) -> str:
    """Minúsculas, sin tildes y solo letras y dígitos separados por un espacio.

    Mismo criterio que `name_key` de categorías ("Café" y "cafe" coinciden). Los símbolos y
    el texto que no es latino desaparecen: la búsqueda es por palabras.
    """
    decomposed = unicodedata.normalize("NFKD", raw)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c)).lower()
    return _NOT_ALNUM.sub(" ", plain).strip()


def build_search_text(
    ocr_lines: tuple[str, ...], tags: tuple[str, ...], caption: str | None
) -> str:
    """Texto indexado de una foto: lo leído por OCR, las etiquetas y la descripción."""
    parts = [normalize_text(" ".join(ocr_lines)), normalize_text(" ".join(tags))]
    if caption:
        parts.append(normalize_text(caption))
    return " ".join(p for p in parts if p)[:MAX_SEARCH_TEXT]


@dataclass(frozen=True)
class SearchQuery:
    """Una foto coincide si, para CADA palabra, contiene alguna de sus variantes (Y entre
    palabras, O entre las variantes de una misma palabra)."""

    groups: tuple[tuple[str, ...], ...]

    def matches(self, search_text: str) -> bool:
        return all(any(variant in search_text for variant in group) for group in self.groups)


def expand_term(token: str) -> tuple[str, ...]:
    """La palabra tal cual más las etiquetas en inglés del diccionario (admite plurales)."""
    variants = [token]
    for candidate in (token, token.removesuffix("es"), token.removesuffix("s")):
        for tag in TERM_TO_TAGS.get(candidate, ()):
            normalized = normalize_text(tag)
            if normalized not in variants:
                variants.append(normalized)
    return tuple(variants)


def parse_search_query(raw: str) -> SearchQuery:
    """Palabras normalizadas y sin repetir; descarta las de una sola letra."""
    tokens = dict.fromkeys(
        t for t in normalize_text(raw[:MAX_QUERY_LENGTH]).split() if len(t) >= MIN_TOKEN_LENGTH
    )
    if not tokens:
        raise InvalidSearchQueryError
    return SearchQuery(tuple(expand_term(t) for t in list(tokens)[:MAX_QUERY_TOKENS]))
