import re

CPF_RE = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
CNPJ_RE = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")

def mascarar_pii(texto: str) -> str:
    texto = CPF_RE.sub("[CPF_REDACTED]", texto)
    texto = CNPJ_RE.sub("[CNPJ_REDACTED]", texto)
    return texto
