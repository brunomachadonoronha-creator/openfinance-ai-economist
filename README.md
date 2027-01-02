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
- Revisa dívidas de pessoas e empresas em `/dividas` (API: `POST /dividas/analisar`): teto do cartão e do cheque
  especial, multa, tarifas, seguro, parcela acima da taxa contratada, quitação, dívidas repetidas, ordem de
  pagamento e pedido ao credor. São indícios com a regra citada, não parecer jurídico. Nada é gravado.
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

As ferramentas originais, diagnostico_financeiro_completo e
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
| FINANCE_REQUESTS_PER_MINUTE | Limite por visitante e processo (padrão 30) |
| FINANCE_CLIENT_IP_HEADER | Cabeçalho com o IP do visitante que o seu proxy sempre sobrescreve. No Render já vale `CF-Connecting-IP`; fora dele, sem esta variável, conta o IP da conexão |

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

## 7. Evolução 0.3: agente de reestruturação financeira

A versão 0.3 amplia o diagnóstico para um ciclo de planejamento, revisão e
acompanhamento, com cálculos determinísticos e dados fornecidos pelo operador.
A apresentação do piloto comercial está em / e /comercial; o painel público é uma **demonstração stateless** com casos fictícios PF e PJ:
`/recuperacao`. A API mantém os endpoints anteriores e acrescenta:

- GET /reestruturar/exemplo?perfil=PF — dados inteiramente fictícios;
- POST /reestruturar/plano — caso RecoveryInput; gera o plano e as projeções;
- POST /reestruturar/revisar — CheckIn com caso, data, status das tarefas,
  economia mensal autodeclarada e valores realizados opcionais; gera revisão
  e prévias dos alertas. Não grava informações ou envia notificações.

As ferramentas MCP adicionais são
planejar_reestruturacao_financeira e acompanhar_reestruturacao_financeira.
Assim como as duas anteriores, só calculam, não enviam mensagens nem gravam
dados ou consultam bancos. Quatro anotações booleanas explícitas em cada tool.

### Cálculo e limites

- **Empréstimos:** analisa prestação, prazo, saldo informado, CET oficial e
  cotação de quitação. Para propostas de parcelas fixas estima taxa mensal e
  anual pela TIR de crédito líquido menos custo pago à vista. CET oficial
  informado permanece separado da estimativa; datas exatas, outros custos e
  taxas variáveis precisam de confirmação. Compara alívio mensal e custo
  nominal total quando o crédito líquido é equivalente à quitação. Não presume
  aprovação, não solicita crédito, não escolhe automaticamente um contrato.
  O valor net_credit é líquido de descontos iniciais e cash_upfront_cost
  representa custo adicional, pago à vista e ainda não descontado.
- **Consórcios:** analisa componentes informados, prestação, crédito, taxa
  administrativa, reserva, seguro, contemplação, reajustes e eventuais
  condições de saída. Simula o total restante com hipóteses de reajuste anual
  de 0%, 5% e 10% da prestação, não previsão do índice do contrato. Não equivale
  taxa de administração à taxa de juros/CET. Não promete contemplação.
- **Despesas:** protege itens essenciais; metas de revisão para despesas
  ajustáveis (hipótese de 10%) e opcionais (25%) podem ser alteradas com
  valores explícitos. Custos operacionais sem meta não são cortados. O agente
  propõe revisão, não cancela serviços.
- **Recuperação:** compara caixa conservador/realista/otimista em 30/60/90 dias,
  projeta 13 semanas por aproximação de fluxo operacional e vencimentos, cria
  tarefas com prazos e objetivos, e diferencia metas de economias realizadas
  declaradas pelo usuário. Parcelas informadas separadamente não devem ser
  incluídas novamente na lista de despesas. Pagamentos anteriores ao dia inicial
  são considerados obrigações pendentes na simulação; confirme a situação e
  atualize as próximas datas após pagar. A projeção não substitui agenda real
  de receitas, mora, juros variáveis ou fluxo de caixa de ERP.
- **Alertas:** tarefas próximas/atrasadas, vencimento de contratos, déficit
  mensal, caixa abaixo da meta, despesas realizadas acima da referência ou
  necessidade de atualizar saldo. Não trata saldo antigo como atual.

Referências: [BCB — CET](https://www.bcb.gov.br/meubc/faqs/p/cuidados-na-hora-de-contratar-uma-operacao-de-credito)
e [BCB — componentes das parcelas de consórcio](https://www.bcb.gov.br/meubc/faqs/p/como-e-feito-o-calculo-do-valor-das-prestacoes).
O motor não lê contratos PDF automaticamente e não consulta ofertas/taxas reais
na internet; é preciso fornecer os valores verificados.

### Acompanhamento privado e Web Push (piloto local opcional)

A API e o painel públicos não armazenam casos nem operam Web Push. Para
experimentar acompanhamento persistente e notificações, existe um serviço
**local, de um único operador**, em `src.recovery.private_api`, separado da
implantação pública. Não publique este serviço na internet e não use dados
reais de clientes até existir autenticação individual, isolamento por tenant,
consentimento, governança e avaliação de segurança de produção.

Em ambiente privado controlado, instale `requirements-private.txt`. Defina:

- RECOVERY_DB_PATH: caminho explícito para um banco local privado, fora do Git;
- RECOVERY_STORAGE_KEY: chave Fernet gerada localmente e guardada como segredo;
  o estado (inclusive assinatura push) é cifrado;
- RECOVERY_LOCAL_TOKEN: token aleatório de pelo menos 32 caracteres, digitado
  no painel local (não guardado no navegador);
- RECOVERY_ENABLE_PUSH=1 somente quando desejar configurar o transporte;
- RECOVERY_VAPID_PUBLIC_KEY: chave pública P-256 codificada em base64url;
- RECOVERY_VAPID_PRIVATE_KEY_FILE: caminho privado para a respectiva chave
  VAPID; nunca faça commit da chave;
- RECOVERY_VAPID_SUBJECT: endereço de contato válido no formato mailto: ou HTTPS.

Gere as chaves localmente com as ferramentas da biblioteca Web Push (py-vapid e
Fernet) conforme sua documentação; não use valores de exemplo em produção.
O modo local inicia em loopback, porta 8001, com o comando:

```bash
python -m src.recovery.private_api
```

Acesse http://127.0.0.1:8001. Faça o cadastro voluntário do dispositivo apenas
depois de aceitar as permissões do navegador e configure fuso, horário silencioso
e limite diário. A inscrição por si só não envia nada. Um service worker
recebe mensagens Web Push, exibe uma notificação genérica (sem valores, dívidas
ou nomes na tela bloqueada) e permite abrir o painel. O transporte é opt-in;
somente endpoints HTTPS de provedores de push conhecidos são aceitos, sem
redirecionamento. O envio utiliza a biblioteca pywebpush e VAPID.

Para avaliar e enviar alertas elegíveis, o operador local pode executar:

```bash
# Um ciclo (sem envio se estiver desativado ou sem assinatura)
python -m src.recovery.push_worker
# Avaliação a cada 5 minutos, se opt-in explícito e configuração válida
python -m src.recovery.push_worker --interval-seconds 300
```

O worker persiste as tentativas cifradas, deduplica alertas, respeita horário de
silêncio e limite diário, evita repetir automaticamente uma tentativa incerta
e desativa assinatura expirada. O navegador/operador pode desativar a inscrição
ou excluir o plano. A exclusão lógica do estado não elimina backups ou todos os
vestígios físicos; gerencie retenção e backups no ambiente autorizado.
Para receber push com a página fechada, o navegador precisa suportar Push API,
service worker e contexto seguro, e o worker precisa permanecer agendado/online.
Os testes simulam o transporte; nenhuma inscrição ou entrega real é realizada
pela CI ou pelo serviço público. Consulte [MDN Push API](https://developer.mozilla.org/en-US/docs/Web/API/Push_API)
e [SDK pywebpush](https://github.com/web-push-libs/pywebpush).
