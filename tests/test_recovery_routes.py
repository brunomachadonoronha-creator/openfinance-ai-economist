from datetime import date,timedelta
from fastapi.testclient import TestClient
from src.api import create_app
from src.recovery.examples import example_case

def test_public_demo_and_routes_stateless(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    with TestClient(create_app({})) as c:
        landing=c.get("/")
        assert landing.status_code==200 and "piloto comercial" in landing.text
        assert c.get("/comercial").status_code==200
        ui=c.get("/recuperacao")
        assert ui.status_code==200 and "Demonstração com dados fictícios" in ui.text
        assert c.get("/recuperacao.js").status_code==200
        assert c.get("/reestruturar/exemplo?perfil=PF").json()["profile"]=="PF"
        case=example_case("PF",date(2027,1,1)).model_dump(mode="json")
        r=c.post("/reestruturar/plano",json=case)
        assert r.status_code==200 and r.json()["baseline"]["potential_monthly_savings"]==430
        r2=c.post("/reestruturar/revisar",json={"case":case,"today":"2027-01-09","current_cash":0})
        assert r2.status_code==200 and r2.json()["alerts"]
        assert c.post("/reestruturar/plano",json={**case,"profile":"bad"}).status_code==422
        assert c.get("/private/state").status_code==404
    assert not list(tmp_path.iterdir())
