"""Best-effort masking for display. Do not treat it as anonymization."""

import re

CPF_RE = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
CNPJ_RE = re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.IGNORECASE)
PHONE_RE = re.compile(r"(?<!\d)(?:\+?55[ .-]?)?\(?\d{2}\)?[ .-]?9?\d{4}[ .-]?\d{4}(?!\d)")
CARD_OR_LONG_ID_RE = re.compile(r"(?<!\d)(?:\d[ .-]?){12,19}(?!\d)")
ACCOUNT_RE = re.compile(r"\b(?:ag[eê]ncia|ag\.?|conta|cc)\s*[:#-]?\s*\d[\d./ -]{2,}", re.IGNORECASE)
UUID_RE = re.compile(r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", re.IGNORECASE)


def mascarar_pii(texto: str) -> str:
    for padrao, substituto in (
        (EMAIL_RE, "[EMAIL_REDACTED]"), (UUID_RE, "[ID_REDACTED]"),
        (CNPJ_RE, "[CNPJ_REDACTED]"), (CPF_RE, "[CPF_REDACTED]"),
        (PHONE_RE, "[PHONE_REDACTED]"), (ACCOUNT_RE, "[ACCOUNT_REDACTED]"),
        (CARD_OR_LONG_ID_RE, "[LONG_ID_REDACTED]"),
    ):
        texto = padrao.sub(substituto, texto)
    return texto
