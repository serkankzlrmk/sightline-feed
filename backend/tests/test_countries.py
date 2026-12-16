import pytest

from app.countries import to_iso3


@pytest.mark.parametrize(
    ("name", "iso3"),
    [
        ("Sudan", "SDN"),
        ("South Sudan", "SSD"),
        ("Niger", "NER"),
        ("Nigeria", "NGA"),
        ("Congo", "COG"),
        ("Democratic Republic of the Congo", "COD"),
        ("Guinea", "GIN"),
        ("Guinea-Bissau", "GNB"),
        ("Dominica", "DMA"),
        ("Dominican Republic", "DOM"),
        ("Türkiye", "TUR"),
        ("Côte d'Ivoire", "CIV"),
        ("Syrian Arab Republic", "SYR"),
        ("occupied Palestinian territory", "PSE"),
        ("Republic of Korea", "KOR"),
        ("Democratic People's Republic of Korea", "PRK"),
        ("Aruba (The Netherlands)", "ABW"),
        ("Canary Islands (Spain)", "ESP"),
    ],
)
def test_known_names(name, iso3):
    assert to_iso3(name) == iso3


def test_world_and_unknown_are_none():
    assert to_iso3("World") is None
    assert to_iso3("Atlantis") is None
