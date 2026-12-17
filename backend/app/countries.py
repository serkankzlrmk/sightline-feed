"""Country name → ISO 3166-1 alpha-3, for names as ReliefWeb writes them."""

import re
from functools import cache

import pycountry

# Names pycountry does not resolve. Sub-national territories map to their country
# so a country filter still finds them. Value None = not a country (e.g. "World").
OVERRIDES: dict[str, str | None] = {
    "World": None,
    "Democratic Republic of the Congo": "COD",
    "occupied Palestinian territory": "PSE",
    "the Republic of North Macedonia": "MKD",
    "Micronesia (Federated States of)": "FSM",
    "Republic of Korea": "KOR",
    "United States Virgin Islands": "VIR",
    "Pitcairn Islands": "PCN",
    "Republic of Naoero": "NRU",
    "Holy See": "VAT",
    "Bonaire, Saint Eustatius and Saba (The Netherlands)": "BES",
    "Saint Martin (France)": "MAF",
    "Sint Maarten (The Netherlands)": "SXM",
    "Canary Islands (Spain)": "ESP",
    "Galapagos Islands (Ecuador)": "ECU",
    "Easter Island (Chile)": "CHL",
}

_PARENT_SUFFIX = re.compile(r"\s*\(.*\)$")  # "Aruba (The Netherlands)" → "Aruba"


@cache
def to_iso3(name: str) -> str | None:
    if name in OVERRIDES:
        return OVERRIDES[name]
    for candidate in (name, _PARENT_SUFFIX.sub("", name)):
        try:
            return pycountry.countries.lookup(candidate).alpha_3
        except LookupError:
            continue
    return None
