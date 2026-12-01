"""HU27: normalización, diccionario y consulta del buscador (dominio puro)."""

import pytest

from app.modules.attachments.domain.errors import InvalidSearchQueryError
from app.modules.attachments.domain.search import (
    MAX_QUERY_TOKENS,
    MAX_SEARCH_TEXT,
    SearchQuery,
    build_search_text,
    expand_term,
    normalize_text,
    parse_search_query,
)
from app.modules.attachments.domain.vocabulary import TERM_TO_TAGS


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("CAFÉ Ñandú", "cafe nandu"),
        ("  TOTAL:  $45.900,00  ", "total 45 900 00"),
        ("Pañales—niño", "panales nino"),
        ("a\tb\nc", "a b c"),
        ("日本語", ""),
        ("!!!", ""),
        ("", ""),
    ],
)
def test_normalize_text(raw: str, expected: str) -> None:
    assert normalize_text(raw) == expected


def test_build_search_text_junta_ocr_etiquetas_y_descripcion() -> None:
    text = build_search_text(
        ("RESTAURANTE El Fogón", "TOTAL 45.900"), ("Food", "pizza"), "A plate of Food"
    )
    assert text == "restaurante el fogon total 45 900 food pizza a plate of food"


def test_build_search_text_omite_partes_vacias() -> None:
    assert build_search_text((), ("food",), None) == "food"
    assert build_search_text(("!!!",), (), "") == ""


def test_build_search_text_tiene_tope() -> None:
    assert len(build_search_text(("a" * 10_000,), (), None)) == MAX_SEARCH_TEXT


def test_expand_term_sin_diccionario_devuelve_la_palabra() -> None:
    assert expand_term("zapatillas") == ("zapatillas",)


def test_expand_term_agrega_etiquetas_en_ingles() -> None:
    assert expand_term("restaurante") == ("restaurante", "restaurant", "food", "dining", "meal")


def test_expand_term_admite_plurales_y_normaliza_etiquetas() -> None:
    assert expand_term("restaurantes") == ("restaurantes", "restaurant", "food", "dining", "meal")
    assert expand_term("buses") == ("buses", "bus", "vehicle", "transport")
    assert expand_term("gasolina")[-1] == "petrol"
    assert "gas station" in expand_term("gasolina")


def test_expand_term_no_repite_variantes() -> None:
    variants = expand_term("pizza")
    assert variants == ("pizza", "food")


def test_el_diccionario_esta_normalizado() -> None:
    for key, tags in TERM_TO_TAGS.items():
        assert key == normalize_text(key) and " " not in key, key
        assert tags and all(t == t.lower() for t in tags), key


def test_parse_search_query_normaliza_y_expande() -> None:
    query = parse_search_query("  Restaurante   45.900 ")
    assert query.groups == (
        ("restaurante", "restaurant", "food", "dining", "meal"),
        ("45",),
        ("900",),
    )


def test_parse_search_query_descarta_repetidas_y_letras_sueltas() -> None:
    assert parse_search_query("pizza PIZZA a y").groups == (("pizza", "food"),)


def test_parse_search_query_limita_las_palabras() -> None:
    query = parse_search_query(" ".join(f"palabra{i}" for i in range(20)))
    assert len(query.groups) == MAX_QUERY_TOKENS


@pytest.mark.parametrize("raw", ["", "   ", "!!! ???", "a", "%", "日本"])
def test_parse_search_query_sin_palabras_utiles(raw: str) -> None:
    with pytest.raises(InvalidSearchQueryError) as exc:
        parse_search_query(raw)
    assert exc.value.code == "INVALID_SEARCH_QUERY"


def test_la_consulta_es_y_entre_palabras_y_o_entre_variantes() -> None:
    query = parse_search_query("restaurante 45")
    assert query.matches("food total 45 900")  # etiqueta en inglés + número
    assert query.matches("restaurante el fogon 45")  # la palabra tal cual
    assert not query.matches("food total 900")  # falta "45"
    assert not query.matches("pizza 45")  # falta restaurante o sus etiquetas


def test_consulta_vacia_de_grupos_coincide_con_todo() -> None:
    assert SearchQuery(()).matches("lo que sea")
