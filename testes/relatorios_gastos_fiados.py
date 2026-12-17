"""Versão 3.2.1: relatórios de Gastos e de Fiados (dia, semana e mês).
Uso: python testes/relatorios_gastos_fiados.py http://localhost:5058   (servidor em modo de teste, senha senha-de-teste)"""
import sys, json
from playwright.sync_api import sync_playwright
URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000").rstrip("/") + "/"
def ok(m): print("OK -", m)
def entrar(b, nome):
    ctx = b.new_context(viewport={"width": 390, "height": 844}, accept_downloads=True); pg = ctx.new_page(); pg.erros = []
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

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    A = entrar(b, "Dono"); J = A.evaluate
    J("""salvarHist([]);CAIXA=[];guardar('mm_caixa',CAIXA);CONTAS=[];guardar('mm_contas',CONTAS);PAGAS=[];guardar('mm_pagas',PAGAS);
       MAQ={ativa:0,lista:[{nome:'Ton',conta:'',deb:2,cred:4,extra:0}]};guardar('mm_maq',MAQ);
       const d0=new Date(),k=n=>{const x=new Date(d0);x.setDate(x.getDate()-n);return chaveDia(x)},t=(n,h)=>{const x=new Date(d0);x.setDate(x.getDate()-n);x.setHours(0,h,0,0);return x.getTime()}; // minutos depois da meia-noite: funciona a qualquer hora
       window.k=k;window.t=t;
       GASTOS=[{ts:t(0,8),dia:k(0),valor:12900,local:'Mercado',tipo:'empresa'},{ts:t(0,9),dia:k(0),valor:3000,local:'mercado ',tipo:'empresa'},
               {ts:t(0,10),dia:k(0),valor:2000,local:'Farmácia',tipo:'pessoal'},{ts:t(0,11),dia:k(0),valor:500,local:'Gás'},
               {ts:t(0,12),dia:k(0),valor:8000,local:'Luz',tipo:'empresa',pid:'luz:2026-11'},
               {ts:t(40,9),dia:k(40),valor:9999,local:'Antigo',tipo:'empresa'}];guardar('mm_gastos',GASTOS);
       PESSOAS=[{id:'celio',nome:'Celio',compras:[{ts:t(0,8),desc:'a',total:5000},{ts:t(40,8),desc:'velho',total:1000}],pagos:[]},
                {id:'ana',nome:'Ana',compras:[{ts:t(0,9),desc:'b',total:2000}],pagos:[]},
                {id:'bia',nome:'Bia',compras:[],pagos:[{ts:t(40,9),valor:700,forma:'Pix'}]},
                {id:'zé',nome:'Zé',compras:[{ts:t(40,9),desc:'c',total:3000}],pagos:[]}];guardar('mm_pessoas',PESSOAS)""")
    J("criaPagamento(PESSOAS[0],2000,'Cartão Crédito');criaPagamento(PESSOAS[1],2000,'Dinheiro')")
    hoje = J("k(0)")

    # ---------------- gastos ----------------
    r = J("relatorioGastos('dia',k(0))")
    assert r["total"] == 26400 and r["n"] == 5 and r["empresa"] == 23900 and r["pessoal"] == 2000 and r["outros"] == 500, r
    assert r["contas"] == 8000 and r["nContas"] == 1
    assert r["locais"][0]["nome"] in ("Mercado", "mercado") and r["locais"][0]["total"] == 15900 and r["locais"][0]["n"] == 2, r["locais"]
    assert [g["local"] for g in r["lista"]][0] == "Luz"
    m = J("relatorioGastos('mes',k(0))")
    assert 9999 not in [g["valor"] for g in m["lista"]] and m["total"] >= 26400
    assert J("relatorioGastos('mes',k(40)).total") >= 9999
    ok("relatório de gastos: total, empresa/pessoal/sem tipo, contas pagas, 'Mercado' e 'mercado ' juntos, período certo")
    J("ir('gastos')"); A.click("#grel"); t = A.inner_text("#v-gastos")
    for frag in ("Relatório de gastos", "Onde mais gastou", "Mercado", "Gastos do período", "Comparado com o mês anterior", "Média por dia", "Dentro disso, contas pagas"):
        assert frag in t, (frag, t)
    A.click("[data-rt=dia]"); t = A.inner_text("#v-gastos"); assert "Comparado com o dia anterior" in t and "R$ 264,00" in t
    A.click("#rant"); assert "Nenhum gasto" in A.inner_text("#v-gastos")
    A.click("[data-rt=semana]"); assert "Dia a dia" in A.inner_text("#v-gastos")
    A.click("[data-rd]"); assert A.locator("[data-rt=dia].on").count() == 1
    with A.expect_download() as dl: A.click("#rbaixa")
    txt = open(dl.value.path(), encoding="utf-8").read()
    assert dl.value.suggested_filename.startswith("gastos-dia-") and "RELATÓRIO DE GASTOS" in txt and "TODOS OS GASTOS" in txt and "Farmácia" in txt, txt
    A.click("#rvolta"); assert A.is_visible("#glista") and A.is_visible("#grel")
    A.click("#grel"); J("ir('registro')"); J("ir('gastos')"); assert A.is_visible("#glista")
    ok("tela de gastos: botão Relatórios, abas, navegação, TXT, Voltar e trocar de tela")

    # ---------------- fiados ----------------
    r = J("relatorioFiados('dia',k(0))")
    assert r["vendido"] == 7000 and r["recebido"] == 4000 and r["taxas"] == 80 and r["liquido"] == 3920, r
    assert r["formas"]["Cartão Crédito"]["total"] == 2000 and r["formas"]["Dinheiro"]["total"] == 2000
    assert r["aberto"] == 5000 + 1000 - 2000 + 3000 and [x["nome"] for x in r["devedores"]] == ["Celio", "Zé"], r["devedores"]
    assert r["creditos"] == 700 and r["nCred"] == 1
    assert {x["nome"]: (x["comprou"], x["pagou"]) for x in r["pessoas"]} == {"Celio": (5000, 2000), "Ana": (2000, 2000)}, r["pessoas"]
    r40 = J("relatorioFiados('dia',k(40))"); assert r40["vendido"] == 4000 and r40["recebido"] == 700
    ok("relatório de fiados: vendido, recebido por forma (taxa do cartão), em aberto, quem deve, créditos e por pessoa")
    J("ir('fiados')"); A.click("#frel"); t = A.inner_text("#v-fiados")
    for frag in ("Relatório do crediário", "No período", "Recebido em", "Cartão Crédito", "Movimento por pessoa", "Quem deve hoje", "Celio", "R$ 70,00"):
        assert frag in t, (frag, t)
    A.click("[data-rt=dia]"); A.click("#rant"); t = A.inner_text("#v-fiados")
    assert "Nada vendido ou recebido no crediário" in t and "Quem deve hoje" in t
    with A.expect_download() as dl: A.click("#rbaixa")
    txt = open(dl.value.path(), encoding="utf-8").read()
    assert dl.value.suggested_filename.startswith("fiados-dia-") and "QUEM DEVE HOJE" in txt and "Celio | R$ 40,00" in txt, txt
    A.click("#rvolta"); assert A.is_visible("#flista") and A.is_visible("#frel")
    ok("tela de fiados: botão Relatórios, período vazio ainda mostra quem deve hoje, TXT e Voltar")
    # sincronização com a tela de relatório aberta não quebra
    B = entrar(b, "Funcionaria"); sync(A, B)
    A.click("#frel"); B.evaluate("criaFiado(PESSOAS.find(p=>p.nome==='Ana'),'novo',1500,chaveDia(new Date()),'')"); sync(B, A)
    J("refrescaTela()"); assert "Relatório do crediário" in A.inner_text("#v-fiados") and J("relatorioFiados('mes',k(0)).vendido") >= 8500
    J("ir('registro')"); A.click("#rrel"); assert "Total vendido" in A.inner_text("#v-registro"); J("refrescaTela()"); assert "Total vendido" in A.inner_text("#v-registro")
    ok("com o relatório aberto, a sincronização atualiza a tela; relatório de vendas continua funcionando")
    assert not A.erros and not B.erros, (A.erros, B.erros)
    ok("nenhum erro de JavaScript")
    b.close()
print("PASSOU")
