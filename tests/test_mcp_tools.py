import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def test_mcp_tools_via_stdio(entrada, tmp_path):
    async def run():
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "src.mcp_server"],
            cwd=str(tmp_path), env={"PYTHONPATH": str(ROOT)},
        )
        async with asyncio.timeout(25):
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.list_tools()
                    assert {t.name for t in result.tools} == {
                        "diagnostico_financeiro_completo", "avaliar_parametros_mercado",
                        "planejar_reestruturacao_financeira", "acompanhar_reestruturacao_financeira"
                    }
                    for tool in result.tools:
                        hints = tool.annotations
                        assert hints is not None
                        assert hints.readOnlyHint is True
                        assert hints.destructiveHint is False
                        assert hints.idempotentHint is True
                        assert hints.openWorldHint is False
                    async def call(name, args):
                        r = await session.call_tool(name, args)
                        assert not r.isError, r.content
                        if r.structuredContent is not None:
                            return r.structuredContent
                        return json.loads(r.content[0].text)
                    a = await call("diagnostico_financeiro_completo", entrada)
                    b = await call("diagnostico_financeiro_completo", entrada)
                    assert a == b
                    assert a["previsibilidade"]["ponto_equilibrio_mensal"] == 10000
                    assert "000.000.000-00" not in str(a)
                    c = await call("avaliar_parametros_mercado", {"perfil": "PF", "receita_mensal": 1000, "gastos": {"aluguel": 300}})
                    assert c["aluguel"]["status"] == "VERDE"
                    bad = await session.call_tool("avaliar_parametros_mercado", {"perfil": "bad", "receita_mensal": 1000, "gastos": {}})
                    assert bad.isError
                    bad_number = await session.call_tool("avaliar_parametros_mercado", {"perfil": "PF", "receita_mensal": True, "gastos": {}})
                    assert bad_number.isError
                    from datetime import date, timedelta
                    from src.recovery.examples import example_case
                    case = example_case("PF", date(2027,1,1)).model_dump(mode="json")
                    plan = await call("planejar_reestruturacao_financeira", {"case":case})
                    assert plan["baseline"]["monthly_net"] == -250
                    updated = await call("acompanhar_reestruturacao_financeira",
                                         {"check":{"case":case,"today":"2027-01-10","current_cash":0}})
                    assert updated["alerts"]
    asyncio.run(run())
    assert not list(tmp_path.iterdir())
