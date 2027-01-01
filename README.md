# Open Finance AI Economist (MCP + API)

Gestor financeiro open source (**MIT**) para Pessoas Físicas (PF) e Empresas (PJ)
no Brasil. Faz diagnósticos e projeções determinísticas com dados fornecidos
pelo usuário. **Não opera contas bancárias, não executa pagamentos e não
recomenda compra/venda de ativos financeiros.**

API de demonstração publicada anteriormente:
- https://openfinance-ai-economist.onrender.com
- Swagger: https://openfinance-ai-economist.onrender.com/docs
- OpenAPI: https://openfinance-ai-economist.onrender.com/openapi.json

A implantação pode estar em outra versão do código; confirme o release antes de
utilizá-la. Use somente dados fictícios ou minimizados na demonstração pública
e nos exemplos.

## O que o sistema faz

- Sinaliza possíveis tarifas e seguros a revisar, duplicidades de lançamentos e
  possível confusão patrimonial PF/PJ. São **indícios**, não cobranças indevidas
  comprovadas nem economias garantidas. Créditos e estornos não contam como
  despesas; IDs repetidos são registros repetidos, não nova cobrança.
- Compara categorias de despesas com parâmetros locais ilustrativos (não cotação
  de mercado em tempo real). Categorias de referência não informadas são marcadas como SEM_DADOS; os três perfis válidos são PF, PJ_COMERCIO e PJ_SERVICOS.
- Calcula ponto de equilíbrio e saldo projetado em 30 dias. Por padrão, entradas
  são a receita mensal e saídas são a soma dos gastos informados, que **deve
  incluir os custos fixos**. Alternativamente, indique entradas_30d e saidas_30d
  explícitas. Custos fixos entram separadamente apenas no cálculo de equilíbrio.
  A margem de contribuição é uma fração (0,40 = 40%).
- Confere somas e aplica um filtro limitado de recomendações de ativos. O status
  de auditoria é uma checagem interna, não auditoria independente, certificação
  de segurança, conformidade com a CVM garantida ou assessoria financeira.
- Expõe duas ferramentas MCP locais. O cliente Pluggy opcional está separado;
  nenhuma ferramenta MCP nem rota da API invoca a Pluggy ou grava auditorias.

## 1. Instalação local (Python 3.12)

```bash
git clone https://github.com/brunomachadonoronha-creator/openfinance-ai-economist.git
cd openfinance-ai-economist
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
```

O SDK MCP Python 1.x com FastMCP é necessário (>=1.29,<2).
Para desenvolvimento, instale requirements-dev.txt em um ambiente separado.

## 2. MCP local (Claude Desktop / cliente compatível)

O transporte é stdio. Inicie pelo módulo na raiz do projeto:

```bash
python -m src.mcp_server
```

Exemplo de configuração do Claude Desktop (substitua o caminho absoluto):

```json
{
  "mcpServers": {
    "openfinance-ai-economist": {
      "command": "/CAMINHO/ABSOLUTO/openfinance-ai-economist/.venv/bin/python",
      "args": ["-m", "src.mcp_server"],
      "env": {"PYTHONPATH": "/CAMINHO/ABSOLUTO/openfinance-ai-economist"}
    }
  }
}
```

As duas ferramentas, diagnostico_financeiro_completo e
avaliar_parametros_mercado, são cálculos sem I/O, sem gravação e sem chamadas
externas. Ambas declaram readOnlyHint=true, destructiveHint=false,
idempotentHint=true e openWorldHint=false, de acordo com o comportamento
testado. Anotações são informações para o cliente, não controles de segurança.

## 3. API e Custom GPT

Inicie localmente, em loopback, sem access log para minimizar gravação de dados:

```bash
uvicorn src.api:app --host 127.0.0.1 --port 8000 --no-access-log
```

Use http://127.0.0.1:8000/docs e http://127.0.0.1:8000/openapi.json.

Exemplo sintético de diagnóstico:

```bash
curl -X POST http://127.0.0.1:8000/analisar \
  -H 'Content-Type: application/json' \
  -d '{"perfil":"PJ_COMERCIO","saldo_atual":1000,"receita_mensal":10000,"gastos_principais":{"aluguel":1000,"folha":3000,"marketing":600},"custos_fixos":4000,"margem_contrib_pct":0.4,"transacoes":[{"id":"exemplo-1","description":"TARIFA TESTE","date":"2026-12-01","amount":-50}]}'
```

Exemplo sintético de semáforo:

```bash
curl -X POST http://127.0.0.1:8000/semaforo \
  -H 'Content-Type: application/json' \
  -d '{"perfil":"PF","receita_mensal":5000,"gastos":{"aluguel":1500,"dividas":500}}'
```

O formato legado (perfil/receita_mensal na query e objeto gastos no corpo)
continua funcional, mas prefira o JSON estruturado para evitar valores em
logs de URL. Em transações, indique direction/type DEBIT ou CREDIT quando
conhecido; quando ausente, valores negativos são saídas e positivos entradas.
IDs de transação ou datas ajudam a identificar suspeitas de duplicidade.
Não inclua CPF, CNPJ, dados bancários, e-mails, nomes ou credenciais.

Para criar uma Action de um Custom GPT, importe o OpenAPI do servidor
autorizado e verificado (precisa de HTTPS acessível ao serviço).
Configure a chave no gerenciador seguro de Actions se FINANCE_API_KEY estiver
ativada. Sugestão de instruções:

```text
Use /analisar ou /semaforo apenas para cálculo com dados fornecidos e minimizados.
Explique os resultados e premissas. Não solicite identificadores pessoais nem
senhas, não declare suspeitas como fatos e não recomende compra ou venda de ativos.
```

### Configuração e limites da API

As operações HTTP são stateless para informações financeiras. O identificador
client_id/account_id legado é aceito somente por compatibilidade e não é usado
para autenticação, consulta ou armazenamento.

| Variável | Finalidade |
| --- | --- |
| FINANCE_API_KEY | Chave de acesso compartilhada opcional (header X-API-Key); não é autenticação individual |
| FINANCE_ALLOWED_ORIGINS | Lista de origens CORS separadas por vírgula, sem curinga |
| FINANCE_MAX_BODY_BYTES | Tamanho máximo da requisição (padrão 262144) |
| FINANCE_REQUESTS_PER_MINUTE | Limite por IP do peer e processo (padrão 30) |

Configure via ambiente, sem versionar os valores reais. Exemplo em .env.example
(o carregamento das variáveis depende do seu gerenciador de ambiente).
Produção com dados reais exige controles adicionais (gateway autenticado,
autorização por usuário, limites de infraestrutura, consentimento e política
de retenção). Não confunda CORS/API key com autorização multiusuário.
Consulte [SECURITY.md](SECURITY.md).

## 4. Integração opcional com Open Finance (Pluggy)

src/openfinance_client.py contém um cliente local com autenticação por ambiente,
listagem paginada de contas e transações /v2/transactions, timeout e tratamento
de erros sem expor o conteúdo retornado pelo serviço. Para usá-lo em um
ambiente próprio, você precisa de consentimento/autorização para os respectivos
IDs de item/conta e do contrato/permissões do provedor; não basta ter o ID.
Configure PLUGGY_CLIENT_ID e PLUGGY_CLIENT_SECRET por um mecanismo seguro.
O cliente retorna dados ao operador local e não faz parte das duas ferramentas
MCP ou dos endpoints públicos. Não foi necessário acesso a conta real para testes.

Referência: https://docs.pluggy.ai/pt/reference/transaction/transactions-list-by-cursor

## 5. Persistência opcional exclusivamente local

Não há persistência automática nas ferramentas ou API. FinanceMemory, em
src/memory.py, é opt-in para operadores locais autorizados. Recebe caminho
explícito, chave de identidade aleatória de pelo menos 32 bytes mantida fora do
repositório e prazo de retenção; salva somente agregados permitidos em tabelas
v2 com chaves pseudônimas por cliente/conta/solicitação. O chamador decide quando
salvar, consultar, purgar ou excluir. A mesma chave de solicitação não é
gravada duas vezes. A chave não deve ser compartilhada entre tenants ou exposta
por interface web; a biblioteca local confia na autorização do operador.
Nada dos históricos legados é migrado ou excluído automaticamente.

## 6. Testes e CI

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python scripts/check_secrets.py
python -m pip_audit --strict -r requirements.txt
```

Os testes usam transações e usuários fictícios, transporte HTTP simulado e
bancos temporários. A suíte exercita as duas ferramentas pelo protocolo MCP:
initialize, tools/list e tools/call; verifica as anotações e que a operação não
cria arquivos. Também cobre limites do semáforo, cenários de caixa, isolamento e
deduplicação da persistência opt-in, CORS, limite de requisições e tamanho,
validação de entradas, privacidade e paginação Pluggy.

A CI é executada em push e pull request (Python 3.12), com permissões de
leitura, checagem de segredos conhecidos e auditoria de dependências. As
verificações não garantem ausência de vulnerabilidades ou de todos os segredos.

## Licença

[MIT](LICENSE).
