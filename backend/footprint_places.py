"""Countries as the Footprint tab names them, and as ClinicalTrials.gov spells them.

China is the mainland here. Hong Kong and Taiwan are counted apart, as the registry and the
map outlines both do, and Puerto Rico is counted apart from the United States except where a
rule says otherwise.
"""

from __future__ import annotations

# ISO code to the outline's number and the name a page prints. A country new to the registers
# is added here, and the check says so.
COUNTRIES = {
    "AE": ("784", "United Arab Emirates"), "AL": ("008", "Albania"), "AM": ("051", "Armenia"),
    "AR": ("032", "Argentina"), "AT": ("040", "Austria"), "AU": ("036", "Australia"),
    "BA": ("070", "Bosnia and Herzegovina"), "BD": ("050", "Bangladesh"),
    "BE": ("056", "Belgium"), "BF": ("854", "Burkina Faso"), "BG": ("100", "Bulgaria"),
    "BH": ("048", "Bahrain"), "BO": ("068", "Bolivia"), "BR": ("076", "Brazil"),
    "BW": ("072", "Botswana"), "BY": ("112", "Belarus"), "CA": ("124", "Canada"),
    "CD": ("180", "DR Congo"), "CH": ("756", "Switzerland"), "CI": ("384", "Côte d'Ivoire"),
    "CL": ("152", "Chile"), "CM": ("120", "Cameroon"), "CN": ("156", "China"),
    "CO": ("170", "Colombia"), "CR": ("188", "Costa Rica"), "CU": ("192", "Cuba"),
    "CY": ("196", "Cyprus"), "CZ": ("203", "Czechia"), "DE": ("276", "Germany"),
    "DK": ("208", "Denmark"), "DO": ("214", "Dominican Republic"), "DZ": ("012", "Algeria"),
    "EC": ("218", "Ecuador"), "EE": ("233", "Estonia"), "EG": ("818", "Egypt"),
    "ES": ("724", "Spain"), "ET": ("231", "Ethiopia"), "FI": ("246", "Finland"),
    "FR": ("250", "France"), "GA": ("266", "Gabon"), "GB": ("826", "United Kingdom"),
    "GE": ("268", "Georgia"), "GH": ("288", "Ghana"), "GM": ("270", "Gambia"),
    "GR": ("300", "Greece"), "GT": ("320", "Guatemala"), "HK": ("344", "Hong Kong"),
    "HN": ("340", "Honduras"), "HR": ("191", "Croatia"), "HU": ("348", "Hungary"),
    "ID": ("360", "Indonesia"), "IE": ("372", "Ireland"), "IL": ("376", "Israel"),
    "IN": ("356", "India"), "IQ": ("368", "Iraq"), "IR": ("364", "Iran"),
    "IS": ("352", "Iceland"), "IT": ("380", "Italy"), "JO": ("400", "Jordan"),
    "JP": ("392", "Japan"), "KE": ("404", "Kenya"), "KH": ("116", "Cambodia"),
    "KR": ("410", "South Korea"), "KW": ("414", "Kuwait"), "KZ": ("398", "Kazakhstan"),
    "LB": ("422", "Lebanon"), "LI": ("438", "Liechtenstein"), "LK": ("144", "Sri Lanka"),
    "LT": ("440", "Lithuania"), "LU": ("442", "Luxembourg"), "LV": ("428", "Latvia"),
    "MA": ("504", "Morocco"), "MC": ("492", "Monaco"), "MD": ("498", "Moldova"),
    "ME": ("499", "Montenegro"), "MK": ("807", "North Macedonia"), "ML": ("466", "Mali"),
    "MT": ("470", "Malta"), "MU": ("480", "Mauritius"), "MW": ("454", "Malawi"),
    "MX": ("484", "Mexico"), "MY": ("458", "Malaysia"), "MZ": ("508", "Mozambique"),
    "NG": ("566", "Nigeria"), "NI": ("558", "Nicaragua"), "NL": ("528", "Netherlands"),
    "NO": ("578", "Norway"), "NP": ("524", "Nepal"), "NZ": ("554", "New Zealand"),
    "OM": ("512", "Oman"), "PA": ("591", "Panama"), "PE": ("604", "Peru"),
    "PH": ("608", "Philippines"), "PK": ("586", "Pakistan"), "PL": ("616", "Poland"),
    "PR": ("630", "Puerto Rico"), "PT": ("620", "Portugal"), "PY": ("600", "Paraguay"),
    "QA": ("634", "Qatar"), "RO": ("642", "Romania"), "RS": ("688", "Serbia"),
    "RU": ("643", "Russia"), "RW": ("646", "Rwanda"), "SA": ("682", "Saudi Arabia"),
    "SE": ("752", "Sweden"), "SG": ("702", "Singapore"), "SI": ("705", "Slovenia"),
    "SK": ("703", "Slovakia"), "SN": ("686", "Senegal"), "SV": ("222", "El Salvador"),
    "SZ": ("748", "Eswatini"), "TH": ("764", "Thailand"), "TN": ("788", "Tunisia"),
    "TR": ("792", "Turkey"), "TW": ("158", "Taiwan"), "TZ": ("834", "Tanzania"),
    "UA": ("804", "Ukraine"), "UG": ("800", "Uganda"), "US": ("840", "United States"),
    "UY": ("858", "Uruguay"), "UZ": ("860", "Uzbekistan"), "VE": ("862", "Venezuela"),
    "VN": ("704", "Vietnam"), "ZA": ("710", "South Africa"), "ZM": ("894", "Zambia"),
    "ZW": ("716", "Zimbabwe")}

# The registry's spelling where it is not the one above.
_REGISTRY = {"Côte d’Ivoire": "CI", "Czech Republic": "CZ", "The Gambia": "GM",
             "Democratic Republic of the Congo": "CD", "Congo, The Democratic Republic of the": "CD",
             "Korea, Republic of": "KR", "Macedonia, The Former Yugoslav Republic of": "MK",
             "Moldova, Republic of": "MD", "Iran, Islamic Republic of": "IR",
             "Russian Federation": "RU", "Swaziland": "SZ", "Turkey (Türkiye)": "TR",
             "Türkiye": "TR", "Viet Nam": "VN"}
_CODES = {**{name: code for code, (_, name) in COUNTRIES.items()}, **_REGISTRY}


def code_of(name: str) -> str | None:
    """The ISO code for a country as the registry writes it, or None where it is new here."""
    return _CODES.get((name or "").strip())
