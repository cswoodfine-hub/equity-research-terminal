"""Whether a trial's endpoint measures the disease it is being read in.

A trial's primary endpoint is what the sponsor set out to show, and that is not always
whether the drug treats the disease. Xgeva's cancer trials count broken bones, Mozobil's
count stem cells collected before a transplant, a dermatology drug's vaccine sub-study
counts antibodies to tetanus, and an obesity drug's kidney study counts filtration rate.
Each is a real result, and none of them says how well the drug treats the breast cancer,
the myeloma, the eczema or the obesity it would be ranked in. ``set_aside`` names the
reason such an endpoint is left out of a disease's ranking, or None where it stands.

The rules are few and each needs two things to agree: what the title measures, and that
the disease is not the thing measured. A fracture is an outcome in osteoporosis, a count of
eosinophils in eosinophilic esophagitis, a filtration rate in kidney disease and an
antibody in a vaccine's own trial, and all of those are kept.

What counts as a fair endpoint is a judgement, made on 2026-12-29 and set out with its
cases in docs/design/clinical-scorecard-statistics.md, section 2.2a.
"""

from __future__ import annotations

import re

SUPPORTIVE = "supportive care"
VACCINE = "vaccine response"
MARKER = "marker"
KIDNEY = "kidney function"

# What a reader is told, for the count of results left out and for a drug left with none.
LABEL = {
    SUPPORTIVE: "a complication of the cancer or its treatment, not the cancer",
    VACCINE: "the response to a vaccine given alongside, not the disease",
    MARKER: "a laboratory marker, not how patients do",
    KIDNEY: "kidney function, not the disease",
}
WHY_NOT = {
    SUPPORTIVE: "supportive care: its results measure a complication of the cancer or its "
                "treatment, not the cancer",
    VACCINE: "its results measure the response to a vaccine given alongside, not the disease",
    MARKER: "its results measure a laboratory marker, not how patients do",
    KIDNEY: "its results measure kidney function, not the disease",
}

_CANCER = re.compile(r"neoplas|carcinoma|cancer|lymphoma|leuk(a)?emia|myeloma|melanoma|sarcoma|"
                     r"glioma|glioblastoma|blastoma|mesothelioma|tumou?r", re.I)
# A cancer indication that is itself about bone or spread keeps its bone endpoints.
_BONE_DISEASE = re.compile(r"\bbone\b|osteo|metasta|giant cell|skeletal", re.I)
_SUPPORTIVE = re.compile(
    r"skeletal[- ]related|\bsres?\b|\bfractures?\b|bone metastas[ie]s[- ]free|"
    r"bone mineral density|\bbmd\b|"
    r"\bcd ?34\b|apheresis|leukapheresis|stem cells? (mobili[sz]|collect)|"
    r"mobili[sz]ation of (stem|cd ?34)|"
    r"\bneutropeni|\bnausea\b|\bvomiting\b|\bemesis\b|\bemetic\b|\bmucositis\b", re.I)

_IMMUNE = re.compile(r"antibod|\btit(er|re)s?\b|sero(conver|protect|respon|positiv)|"
                     r"immun(e|oglobulin|ogenicity)|\bigg\b|\bigm\b|respon[ds]", re.I)
_ANTIGEN = re.compile(r"tetanus|diphtheria|pneumococc|meningococc|influenza|\bflu\b|vaccin|"
                      r"\btdap\b|keyhole|\bklh\b|hemagglutin|haemagglutin", re.I)
_INFECTION = re.compile(r"infect|influenza|virus|viral|pneumo(cocc|nia)|mening|hepatitis|"
                        r"covid|sars|tetanus|diphtheria|pertussis|zoster|herpes|measles|"
                        r"papilloma|immunization|vaccin|bacter|malaria|dengue|polio|rabies|"
                        r"chickenpox|varicella|rubella|mumps|cholera|typhoid|\bflu\b", re.I)

_GENE = re.compile(r"gene expression|\bm-?rna\b[^|]{0,20}\b(expression|levels?)\b|transcriptom", re.I)
_CELLS = re.compile(r"(eosinophil|mast cell|neutrophil|lymphocyte|macrophage|t[- ]cell|"
                    r"inflammatory cell)", re.I)
_TISSUE = re.compile(r"sputum|submucos|bronchial|lavage|biops|\bper mm|/mm|airway", re.I)
_CELL_DISEASE = re.compile(r"eosin|mastocyt|neutrop|leuk|lymphom|immunodef|hiv|cytop|"
                           r"histiocyt", re.I)
_AMYLOID = re.compile(r"amyloid|centiloid|\bsuvr\b|\btau pet\b", re.I)
_DEMENTIA = re.compile(r"alzheimer|dementia|cognitive", re.I)

# "eGFR" is a filtration rate and "EGFR" a receptor in lung cancer: only the case tells them
# apart, so the abbreviation is read in the case it is written in.
_KIDNEY = re.compile(r"\b[em]GFR\b|(?i:glomerular filtration|creatinine clearance)")
# Where a filtration rate is the disease, or a recognised part of it.
_KIDNEY_DISEASE = re.compile(
    r"kidney|renal|nephr|nephro|glomerul|fabry|cystin|oxaluri|h(a)?emolytic|lupus|diabet|"
    r"hypertens|transplant|heart|cardi|gout|amyloid|myeloma|vasculit|hepat|cirrho|"
    r"liver|alport|acidosis|tubul", re.I)


def disease_text(indication: dict | None) -> str:
    """The disease's name and every heading it is read across, as one text."""
    ind = indication or {}
    names = [ind.get("name"), *(m if isinstance(m, str) else (m or {}).get("name")
                                for m in ind.get("members") or [])]
    return " | ".join(n for n in names if n)


def set_aside(title: str | None, disease: str | None, vaccine: bool = False) -> str | None:
    """Why this endpoint says nothing about how well a drug treats this disease, or None.

    ``disease`` is the text of ``disease_text``. ``vaccine`` is true for a drug that is
    itself a vaccine, whose antibody response is what it is for."""
    t, d = title or "", disease or ""
    if _CANCER.search(d) and not _BONE_DISEASE.search(d) and _SUPPORTIVE.search(t):
        return SUPPORTIVE
    if (not vaccine and not _INFECTION.search(d) and _ANTIGEN.search(t)
            and _IMMUNE.search(t)):
        return VACCINE
    if _GENE.search(t):
        return MARKER
    if _CELLS.search(t) and _TISSUE.search(t) and not (_CELL_DISEASE.search(d)
                                                       or _CANCER.search(d)):
        return MARKER
    if _DEMENTIA.search(d) and _AMYLOID.search(t):
        return MARKER
    if _KIDNEY.search(t) and not _KIDNEY_DISEASE.search(d):
        return KIDNEY
    return None
