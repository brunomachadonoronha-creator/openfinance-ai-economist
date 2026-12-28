# Open Finance AI Economist (MCP + API)

Gestor financeiro autônomo open source (**MIT**) para Pessoas Físicas (PF) e Empresas (PJ) no Brasil, com suporte ao **Open Finance Brasil** (via *Meu Pluggy* gratuito).

* **API Pública (gratuita):** `https://openfinance-ai-economist.onrender.com`
* **Documentação interativa (Swagger):** `https://openfinance-ai-economist.onrender.com/docs`
* **Esquema OpenAPI:** `https://openfinance-ai-economist.onrender.com/openapi.json`

## O que o sistema faz
* **Caçador de vazamentos:** detecta cobranças duplicadas, tarifas bancárias excessivas, seguros não reembolsáveis e confusão patrimonial (PF ↔ PJ).
* **Semáforo financeiro:** compara aluguel, folha, marketing e dívidas com parâmetros de mercado em linguagem simples (Verde / Amarelo / Vermelho).
* **Previsibilidade de caixa:** calcula Ponto de Equilíbrio e alerta sobre risco de quebra de caixa em 30 dias.
* **Agente Auditor Global:** valida os cálculos e bloqueia recomendações fora das regras da CVM antes de liberar o plano de ação.

---

## 1. Como usar no ChatGPT (Custom GPT) — sem instalar nada

1. No ChatGPT, vá em **Explorar GPTs → Criar** (*Create a GPT*).
2. Na aba **Configurar**, cole as instruções abaixo no campo **Instruções**:
   ```text
   Você é o Open Finance AI Economist, um gestor financeiro PF/PJ para o Brasil.
   Sempre que o usuário informar receita, saldo, custos ou extrato, chame a action /analisar ou /semaforo.
   Apresente o diagnóstico em linguagem simples, destacando vazamentos, mistura PF/PJ, semáforo em reais e o selo do Agente Auditor Global.
   Nunca recomende compra ou venda de ativos financeiros (trava CVM).
