"""Versão 3.3.0: gastos com data e hora (lançar em outro dia e mudar a data ao editar).
Uso: python testes/gastos_data.py http://localhost:5058   (servidor em modo de teste, senha senha-de-teste)"""
import sys
from datetime import datetime, timedelta
from playwright.sync_api import sync_playwright
URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000").rstrip("/") + "/"
def ok(m): print("OK -", m)
def entrar(b, nome):
    ctx = b.new_context(viewport={"width": 390, "height": 844}); pg = ctx.new_page(); pg.erros = []
    pg.on("pageerror", lambda e: pg.erros.append(str(e)))
    pg.goto(URL); pg.fill("#lsenha", "senha-de-teste"); pg.fill("#lnome", nome); pg.check("#lmanter")
    pg.click("#lentrar"); pg.wait_for_timeout(1500)
    if pg.is_visible("#modalSync"): pg.locator("#sbtns button").first.click(); pg.wait_for_timeout(800)
    pg.evaluate("pulsar=async()=>{}")
    return pg
def sync(*pgs):
    for _ in range(2):
        for pg in pgs:
            pg.evaluate("sincronizar()"); pg.wait_for_function("!sync.rodando", timeout=8000)
def anota(pg, texto, data=None, hora=None, tipo="#tEmp"):
    pg.fill("#gi", texto)
    if data: pg.fill("#gdt", data)
    if hora: pg.fill("#gh", hora)
    pg.click("#gb"); pg.wait_for_timeout(100)
    if pg.is_visible(tipo): pg.click(tipo)
    pg.wait_for_timeout(100)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    A = entrar(b, "Dono"); J = A.evaluate
    J("GASTOS=[];guardar('mm_gastos',GASTOS);PAGAS=[];guardar('mm_pagas',PAGAS)"); A.wait_for_timeout(50)
    hoje = J("chaveDia(new Date())")
    ontem = (datetime.strptime(hoje, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    dez = (datetime.strptime(hoje, "%Y-%m-%d") - timedelta(days=10)).strftime("%Y-%m-%d")
    J("ir('gastos')")
    assert A.input_value("#gdt") == hoje and "hora de agora" in A.inner_text("#gdica")

    # 1. sem mexer: data e hora de agora
    antes = J("Date.now()"); anota(A, "13,49 mercado")
    g = J("GASTOS.find(g=>g.local==='mercado')")
    assert g["valor"] == 1349 and g["dia"] == hoje and antes - 1000 <= g["ts"] <= J("Date.now()") and "em" not in g, g
    assert "Anotado (Empresa): R$ 13,49 - mercado" in A.inner_text("#gmsg")
    ok("'13,49 mercado' sem mexer na data fica com a data e hora de agora")

    # 2. outra data e hora (caderno)
    anota(A, "50 - Gás", dez, "08:30")
    g = J("GASTOS.find(g=>g.local==='Gás')"); d = J(f"new Date({g['ts']}).toString()")
    assert g["dia"] == dez and " 08:30:" in d, (g, d)
    assert dez.split("-")[2] + "/" + dez.split("-")[1] in A.inner_text("#gmsg")
    # o próximo continua no mesmo dia (como no crediário)
    assert A.input_value("#gdt") == dez and "Lançando no dia" in A.inner_text("#gdica")
    anota(A, "20 - Pão")
    assert J("GASTOS.find(g=>g.local==='Pão').dia") == dez
    ok("lançar em outro dia com hora (10 dias atrás, 08:30); o próximo gasto continua naquele dia")
    A.fill("#gdt", hoje); anota(A, "7 - Água")
    assert J("GASTOS.find(g=>g.local==='Água').dia") == hoje and A.input_value("#gdt") == hoje
    ok("voltando a data para hoje, o próximo gasto é de hoje")

    # 3. data no futuro não pode
    amanha = (datetime.strptime(hoje, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
    n = J("GASTOS.length"); A.evaluate(f"document.getElementById('gdt').removeAttribute('max')")
    A.fill("#gi", "5 - futuro"); A.fill("#gdt", amanha); A.click("#gb"); A.wait_for_timeout(100)
    assert J("GASTOS.length") == n and "futuro" in A.inner_text("#gmsg")
    ok("data no futuro é recusada")

    # 4. editar: muda valor e data; o id de sincronização (ts) não muda
    J("ir('catalogo');ir('gastos')")
    B = entrar(b, "Funcionaria"); sync(A, B)
    i = J("GASTOS.findIndex(g=>g.local==='mercado')"); ts0 = J(f"GASTOS[{i}].ts")
    A.click(f"[data-e='{i}']")
    assert A.input_value("#gi") == "13,49 - mercado" and A.input_value("#gdt") == hoje
    A.fill("#gi", "14,90 - mercado"); A.fill("#gdt", ontem); A.fill("#gh", "19:45"); A.click("#gb"); A.wait_for_timeout(100); A.click("#tEmp"); A.wait_for_timeout(100)
    g = J(f"GASTOS.find(g=>g.ts==={ts0})")
    assert g["valor"] == 1490 and g["dia"] == ontem and g["em"] and " 19:45:" in J(f"new Date({g['em']}).toString()"), g
    assert "Alterado: R$ 14,90 - mercado" in A.inner_text("#gmsg")
    t = A.inner_text("#glista"); assert "19:45" in t and "(editado)" in t
    ok("editar muda o valor e passa o gasto para ontem às 19:45")
    sync(A, B)
    gb = B.evaluate(f"GASTOS.find(g=>g.ts==={ts0})")
    assert gb["dia"] == ontem and gb["em"] == g["em"] and B.evaluate("GASTOS.length") == J("GASTOS.length")
    assert B.evaluate(f"relatorioGastos('dia','{ontem}').total") == 1490 and B.evaluate(f"relatorioGastos('dia','{hoje}').lista.every(x=>x.local!=='mercado')")
    ok("no outro aparelho o gasto aparece em ontem (relatórios também), sem duplicar")
    # editar sem mexer na data mantém a data
    i = J(f"GASTOS.findIndex(g=>g.ts==={ts0})"); A.click(f"[data-e='{i}']"); A.fill("#gi", "15 - mercado"); A.click("#gb"); A.wait_for_timeout(100); A.click("#tEmp"); A.wait_for_timeout(100)
    g2 = J(f"GASTOS.find(g=>g.ts==={ts0})"); assert g2["valor"] == 1500 and g2["em"] == g["em"] and g2["dia"] == ontem
    ok("editar só o valor mantém a data escolhida")

    # 5. os dois aparelhos editam o mesmo gasto ao mesmo tempo: não duplica
    i = B.evaluate(f"GASTOS.findIndex(g=>g.ts==={ts0})")
    B.evaluate(f"editaGasto(GASTOS[{i}],1600,'mercado','empresa')")
    J(f"editaGasto(GASTOS.find(g=>g.ts==={ts0}),1500,'mercado','empresa',new Date('{dez}T10:00').getTime())")
    sync(A, B); sync(A, B)
    assert J(f"GASTOS.filter(g=>g.ts==={ts0}).length") == 1 == B.evaluate(f"GASTOS.filter(g=>g.ts==={ts0}).length")
    assert J(f"JSON.stringify(GASTOS.find(g=>g.ts==={ts0}))") == B.evaluate(f"JSON.stringify(GASTOS.find(g=>g.ts==={ts0}))")
    ok("dois aparelhos editando o mesmo gasto: fica um só, igual nos dois")

    # 6. conta paga: mudar a data mantém a ligação com a conta
    J("""const d=new Date();PAGAS.push({pid:'pl',cid:'c1',nome:'Luz',mes:mesDe(d),venc:'05/'+p2(d.getMonth()+1),valor:9000,ts:d.getTime()});
       novoGasto(9000,'Luz','empresa',Date.now());GASTOS.find(g=>g.local==='Luz').pid='pl';guardar('mm_pagas',PAGAS);guardar('mm_gastos',GASTOS)""")
    J(f"editaGasto(GASTOS.find(g=>g.pid==='pl'),9500,'Luz','empresa',new Date('{ontem}T09:00').getTime())")
    assert J("PAGAS.find(x=>x.pid==='pl').valor") == 9500 and J("GASTOS.find(g=>g.pid==='pl').dia") == ontem
    ok("gasto de conta paga: muda a data e o valor, continua ligado à conta")

    # 7. listas, relatórios e backup usam a data escolhida
    J("ir('gastos')"); assert dez.split("-")[2] + "/" + dez.split("-")[1] + "/" + dez[:4] + " às 10:00" in A.inner_text("#glista")
    txt = J("textoBackup()"); linha = [l for l in txt.split("\n") if "| mercado |" in l][0]
    assert dez.split("-")[2] + "/" + dez.split("-")[1] in linha, linha
    r = J(f"relatorioGastos('mes','{dez}')"); assert any(x["local"] == "mercado" for x in r["lista"])
    ok("backup e relatórios mostram a data escolhida")
    assert not A.erros and not B.erros, (A.erros, B.erros)
    ok("nenhum erro de JavaScript")
    b.close()
print("PASSOU")
