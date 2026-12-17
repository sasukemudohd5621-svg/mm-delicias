"""Casos difíceis do caixa: dois aparelhos abrindo juntos, reabrir, venda depois de finalizar, fechar de madrugada.
Uso: python testes/caixa_casos.py http://localhost:5058"""
import sys, json, random
from datetime import datetime, timedelta
from playwright.sync_api import sync_playwright
URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000").rstrip("/") + "/"
random.seed(int(sys.argv[2]) if len(sys.argv) > 2 else 7)
RELOGIO = """(()=>{const D=Date;let off=0;window.__off=o=>{off=o};
class FD extends D{constructor(...a){if(a.length===0)super(D.now()+off);else super(...a)} static now(){return D.now()+off}}
window.Date=FD;})();"""
falhas = []
def chk(cond, msg):
    if not cond: falhas.append(msg); print("FALHA -", msg)
def entrar(b, nome):
    ctx = b.new_context(viewport={"width": 390, "height": 844}); ctx.add_init_script(RELOGIO)
    pg = ctx.new_page(); pg.erros = []; pg.on("pageerror", lambda e: pg.erros.append(str(e)))
    pg.goto(URL); pg.fill("#lsenha", "senha-de-teste"); pg.fill("#lnome", nome); pg.check("#lmanter")
    pg.click("#lentrar"); pg.wait_for_timeout(1500)
    if pg.is_visible("#modalSync"): pg.locator("#sbtns button").first.click(); pg.wait_for_timeout(800)
    pg.evaluate("pulsar=async()=>{}")
    return pg
def sync(*pgs):
    for _ in range(2):
        for pg in pgs:
            pg.evaluate("sincronizar()"); pg.wait_for_function("!sync.rodando", timeout=10000)
def hora(pgs, dt):
    off = int((dt - datetime.now()).total_seconds() * 1000)
    for pg in pgs: pg.evaluate(f"__off({off})")

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    A = entrar(b, "Dono"); B = entrar(b, "Funcionaria"); AP = [A, B]
    A.evaluate("CAIXA=[];guardar('mm_caixa',CAIXA);CONTAGENS=[];guardar('mm_contagens',CONTAGENS);salvarHist([])"); sync(A, B)
    hoje = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    d1 = hoje - timedelta(days=3); k1 = d1.strftime("%Y-%m-%d")
    # 1) os dois aparelhos abrem o dia ao mesmo tempo (sem sincronizar entre si) com R$ 100
    hora(AP, d1 - timedelta(hours=10)); A.evaluate("abreCaixa(5000,'')"); sync(A, B)  # dia anterior terminou com 50
    hora(AP, d1.replace(hour=8))
    A.evaluate("abreDia({10000:1})"); B.evaluate("abreDia({10000:1})")
    sync(A, B)
    print("1) dois abrindo juntos: saldo", A.evaluate("saldoCaixa()"), "deveria ter", A.evaluate(f"resumoCaixaDia('{k1}').esperado"))
    assert A.evaluate("saldoCaixa()") == 10000 == B.evaluate("saldoCaixa()") == A.evaluate(f"resumoCaixaDia('{k1}').esperado")
    # 2) finaliza e depois reabre no mesmo dia
    hora(AP, d1.replace(hour=12)); A.evaluate("movCaixa('venda',1000,'x')")
    A.evaluate("finalizaDia({10000:1,1000:1})")
    hora(AP, d1.replace(hour=13)); A.evaluate("abreDia({10000:1,1000:1})")
    hora(AP, d1.replace(hour=14)); A.evaluate("movCaixa('venda',500,'y')")
    r = A.evaluate(f"resumoCaixaDia('{k1}')")
    print("2) finalizou e reabriu: início", r["ini"]["total"], "deveria", r["esperado"], "contado", r["contado"], "dif", r["dif"], "| saldo", A.evaluate("saldoCaixa()"))
    assert r["fech"] is None and r["esperado"] == 11500 == A.evaluate("saldoCaixa()")
    # 3) vendas depois de finalizar
    d2 = d1 + timedelta(days=1); k2 = d2.strftime("%Y-%m-%d")
    hora(AP, d2.replace(hour=8)); A.evaluate(f"abreDia({{10000:1,1000:1,500:1}})")
    hora(AP, d2.replace(hour=18)); A.evaluate("finalizaDia({10000:1,1000:1,500:1})")
    hora(AP, d2.replace(hour=19)); A.evaluate("movCaixa('venda',700,'z')")
    A.evaluate("ir('caixa')"); hora(AP, d2.replace(hour=19, minute=5)); A.evaluate("renderCaixa()")
    print("3) venda depois de finalizar: saldo", A.evaluate("saldoCaixa()"), "| tela:", A.inner_text("#v-caixa .resumo").replace("\n", " | ")[:300])
    assert "Depois de finalizar entrou R$ 7,00" in A.inner_text("#v-caixa")
    # 4) fecha depois da meia-noite
    d3 = d2 + timedelta(days=1); k3 = d3.strftime("%Y-%m-%d")
    hora(AP, d3.replace(hour=8)); A.evaluate("abreDia({10000:1,1000:1,500:1,200:1})")
    hora(AP, d3.replace(hour=22)); A.evaluate("movCaixa('venda',300,'w')")
    hora(AP, d3 + timedelta(days=1, minutes=20)); A.evaluate("finalizaDia({10000:1,1000:1,500:1,200:2,100:1})")
    print("4) finalizou 00:20: dia", k3, "fech", A.evaluate(f"!!resumoCaixaDia('{k3}').fech"), "| dia seguinte fech", A.evaluate(f"!!resumoCaixaDia(chaveDia(new Date())).fech"))
    r = A.evaluate(f"resumoCaixaDia('{k3}')"); print("   ", r["esperado"], r["contado"], r["dif"], r["vendas"])
    assert r["fech"] and r["dif"] == 0 and r["vendas"] == 300
    A.evaluate("ir('caixa')"); A.evaluate(f"cxComp='{k3}';renderCaixa()"); assert "Confere" in A.inner_text("#v-caixa")
    # 5) remover a abertura de hoje volta ao saldo de antes
    s0 = A.evaluate("saldoCaixa()"); A.evaluate("abreDia({5000:1})"); assert A.evaluate("saldoCaixa()") == 5000
    A.evaluate("CAIXA=CAIXA.filter(m=>m.id!==CAIXA[CAIXA.length-1].id);guardar('mm_caixa',CAIXA)"); assert A.evaluate("saldoCaixa()") == s0
    # 6) dados antigos (abertura sem alvo, de versões velhas) continuam somando
    A.evaluate("CAIXA.push({id:'mold',ts:Date.now(),dia:chaveDia(new Date()),tipo:'inicial',valor:100,motivo:''})"); assert A.evaluate("saldoCaixa()") == s0 + 100
    print("TODOS OS CASOS OK")
    # 5) remove a abertura do registro do caixa
    k4 = (d3 + timedelta(days=1)).strftime("%Y-%m-%d")
    print("erros", A.erros, B.erros)
    b.close()
