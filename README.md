# Open Finance AI Economist (MCP + API)

Gestor financeiro autônomo open source (MIT) conectado ao **Open Finance Brasil** (via *Meu Pluggy* gratuito) para Pessoas Físicas (PF) e Empresas (PJ).

## O que o sistema faz
* **Caçador de vazamentos:** detecta cobranças duplicadas, tarifas excessivas, seguros não reembolsáveis e confusão patrimonial (PF ↔ PJ).
* **Semáforo financeiro:** compara aluguel, folha, marketing e dívidas com parâmetros de mercado em linguagem simples.
* **Previsibilidade de caixa:** calcula Ponto de Equilíbrio e projeta risco de quebra de caixa em 30 dias.
* **Agente Auditor Global:** revisa todos os cálculos e bloqueia recomendações fora das regras da CVM antes de liberar o plano.
* **Dupla integração gratuita:** pronto para rodar como **Servidor MCP** (Claude Desktop / Cursor) e como **API REST / OpenAPI** (ChatGPT, Gemini e sites).

## Como rodar a API (ChatGPT / Gemini / Web)
```bash
pip install -r requirements.txt
uvicorn src.api:app --reload
