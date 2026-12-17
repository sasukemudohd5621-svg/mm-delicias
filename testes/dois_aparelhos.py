"""Dois aparelhos (dono e funcionária) no Chrome, repetindo os casos que acharam bugs na 3.1.0.
Uso: python testes/dois_aparelhos.py http://localhost:5058   (servidor em modo de teste, senha senha-de-teste)"""
import sys
from playwright.sync_api import sync_playwright
URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000").rstrip("/") + "/"


def ok(m): print("OK -", m)


def entrar(b, nome):
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page(); pg.erros = []
    pg.on("pageerror", lambda e: pg.erros.append(str(e)))
    pg.goto(URL); pg.fill("#lsenha", "senha-de-teste"); pg.fill("#lnome", nome); pg.check("#lmanter"); pg.click("#lentrar"); pg.wait_for_timeout(1500)
    return pg


def sync(*pgs):
    for _ in range(2):
        for pg in pgs:
            pg.evaluate("sincronizar()"); pg.wait_for_function("!sync.rodando", timeout=5000)


with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    A = entrar(b, "Celular do dono")
    A.evaluate("PRODUTOS=[];guardar('mm_prod',PRODUTOS)")
    if A.is_visible("#modalSync"): A.locator("#sbtns button").first.click()
    A.wait_for_timeout(600)
    A.evaluate("ir('estoque')")
    for n, pr, cu, q in [("Fritos", "5,00", "2,00", "40"), ("Assados", "7,00", "3,00", "30"), ("Lata", "7,00", "3,50", "24")]:
        A.fill("#en", n); A.fill("#ep", pr); A.fill("#ec", cu); A.fill("#eq", q); A.click("#ea"); A.wait_for_timeout(80)

    # subdividir a Lata que já tem 24: não pode virar 48
    A.locator("[data-sa='2']").click()
    for n, q, c in [("Coca", "12", "4,00"), ("Pepsi", "12", "3,00")]:
        A.fill("#sn", n); A.fill("#sq", q); A.fill("#scu", c); A.click("[data-sadd='2']"); A.wait_for_timeout(80)
    subs = A.evaluate("PRODUTOS[2][4].map(x=>[x.nome,x.qtd])")
    assert A.evaluate("PRODUTOS[2][2]") == 24 and subs == [["Coca", 12], ["Pepsi", 12]], subs
    ok("subdividir 24 latas em Coca 12 e Pepsi 12 mantém 24 (antes virava 48)")
    A.fill("#sn", "Guaraná"); A.fill("#sq", "5"); A.click("[data-sadd='2']"); A.wait_for_timeout(80)
    assert A.evaluate("PRODUTOS[2][2]") == 29
    ok("subdivisão com mercadoria nova (sem a caixinha marcada) soma ao estoque: 29")

    # caixa: abrir o dia define o saldo
    A.evaluate("ir('caixa')"); A.fill("#cxv", "100,00"); A.click("[data-cx='inicial']")
    assert A.evaluate("saldoCaixa()") == 10000
    A.fill("#cxv", "100,00"); A.click("[data-cx='inicial']")
    assert A.evaluate("saldoCaixa()") == 10000, A.evaluate("saldoCaixa()")
    A.fill("#cxv", "20,00"); A.click("[data-cx='retirar']"); A.fill("#cxv", "120,00"); A.click("[data-cx='inicial']")
    assert A.evaluate("saldoCaixa()") == 12000
    ok("'Abrir o dia' com R$ 100 duas vezes deixa R$ 100 (antes ficava R$ 200); depois definir R$ 120 deixa R$ 120")
    A.evaluate("contagem={'5000':2,'1000':1,'500':1};listaContagem()"); A.click("#cxusar"); A.click("#msim")
    assert A.evaluate("saldoCaixa()") == 11500
    ok("'Usar a contagem como saldo' acerta o caixa para o total contado (R$ 115,00)")

    sync(A)
    B = entrar(b, "Celular da funcionária")
    if B.is_visible("#modalSync"): B.locator("#sbtns button").first.click(); B.wait_for_timeout(800)
    assert B.evaluate("PRODUTOS[2][4][0].custo") == 400 and B.evaluate("saldoCaixa()") == 11500

    # mesas guardadas ao mesmo tempo
    A.evaluate("ir('catalogo')"); B.evaluate("ir('catalogo')")
    A.locator(".prod[data-i='0']").click(); A.click("#gp")
    B.locator(".prod[data-i='1']").click(); B.locator(".prod[data-i='1']").click(); B.click("#gp")
    sync(A, B)
    for pg in (A, B):
        assert pg.evaluate("mesas.map(m=>descMesa(m)).sort().join('|')") == "1 Fritos|2 Assados", pg.evaluate("mesas")
        assert pg.locator(".mesa").count() == 2
    ok("dono e funcionária guardando pedido ao mesmo tempo: as duas mesas aparecem nos dois aparelhos (antes uma sumia)")

    # a mesma mesa aberta nos dois
    B.evaluate("pulsar=async()=>{}")  # a funcionária ainda não recebeu a novidade: os dois tocam quase juntos
    A.evaluate("ir('catalogo')"); mid = A.evaluate("mesas.find(m=>descMesa(m)==='1 Fritos').id")
    A.locator(f"[data-mid='{mid}']").click(); A.wait_for_function("!abrindoMesa", timeout=5000)
    A.click("#abrir"); A.locator("[data-met='Pix']").click(); A.click("#fin"); A.click("#nova")
    assert B.locator(f"[data-mid='{mid}']").count() == 1  # na tela dela a mesa ainda aparece
    B.locator(f"[data-mid='{mid}']").click(); B.wait_for_function("!abrindoMesa", timeout=5000)
    assert B.evaluate("itens()") == 0 and B.is_visible("#toast") and "outro aparelho" in B.text_content("#toast")
    sync(A, B)
    assert A.evaluate("lerHist().filter(x=>x.desc==='1 Fritos').length") == 1
    ok("a mesma mesa aberta nos dois: o segundo aparelho avisa 'já foi aberta em outro aparelho' e a venda não duplica")

    # distribuir a mesma venda nos dois
    B.evaluate("cart={2:2};extras=[];metodo='Pix';finalizar();fim=null"); sync(B, A)
    A.evaluate("ir('estoque')"); B.evaluate("ir('estoque')")
    A.wait_for_timeout(1100)
    A.locator("[data-ds='2:0']").click(); A.wait_for_function("!distribuindo"); A.wait_for_timeout(1100)
    A.locator("[data-ds='2:0']").click(); A.wait_for_function("!distribuindo"); sync(A)
    B.wait_for_timeout(1100)
    B.locator("[data-ds='2:1']").click(); B.wait_for_function("!distribuindo")
    sync(A, B)
    assert A.evaluate("PRODUTOS[2][2]") == 27 and B.evaluate("PRODUTOS[2][2]") == 27, (A.evaluate("PRODUTOS[2]"), B.evaluate("PRODUTOS[2]"))
    ok("2 latas vendidas e distribuídas no dono; a funcionária tenta distribuir de novo e é avisada: saem só 2 (29 → 27)")

    for pg in (A, B):
        assert not pg.erros, pg.erros
    ok("nenhum erro de JavaScript nos dois aparelhos")
    b.close()
print("\nTESTE COM DOIS APARELHOS PASSOU")
