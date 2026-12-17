"""Abrir o app sem internet e com o servidor dormindo (aparelho com 'Manter login').
Uso: python testes/sem_internet.py http://localhost:5058"""
import sys
from playwright.sync_api import sync_playwright
URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000").rstrip("/") + "/"


def ok(m): print("OK -", m)


with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 390, "height": 844}); pg = ctx.new_page()
    erros = []; pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.goto(URL); pg.fill("#lsenha", "senha-de-teste"); pg.check("#lmanter"); pg.click("#lentrar"); pg.wait_for_timeout(1200)
    if pg.is_visible("#modalSync"): pg.locator("#sbtns button").first.click(); pg.wait_for_timeout(500)
    pg.evaluate("PRODUTOS=[['Fritos',500,40,1,[],0,0,200]];guardar('mm_prod',PRODUTOS);renderGrid()"); pg.wait_for_timeout(1500)

    # 1) servidor dormindo: as respostas ficam presas
    presos = []
    pg.route("**/api/**", lambda r: presos.append(r))
    pg.reload(wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
    assert not pg.is_visible("#login"), "a tela de senha cobriu o app"
    assert pg.locator(".prod").count() == 1
    pg.evaluate("cart={0:2};extras=[];metodo='Dinheiro';recebido='10,00';finalizar();fim=null")
    ok("servidor dormindo: o app abre direto e dá para vender (antes ficava preso em 'Verificando...')")
    pg.unroute("**/api/**")
    for r in presos:
        try: r.continue_()
        except Exception: pass
    pg.wait_for_function("sync.ligado", timeout=20000)
    pg.evaluate("sincronizar()"); pg.wait_for_function("!sync.rodando")
    assert pg.text_content("#sinc").strip() == "● Sincronizado"
    ok("quando o servidor acorda, sincroniza sozinho")

    # 2) sem internet nenhuma
    ctx.set_offline(True)
    pg.reload(wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
    assert not pg.is_visible("#login")
    assert "Sem conexão" in pg.text_content("#sinc")
    pg.evaluate("cart={0:1};extras=[];metodo='Pix';finalizar();fim=null")
    n = pg.evaluate("lerHist().length")
    ok("sem internet: o app abre (do celular) e a venda é salva no aparelho")
    ctx.set_offline(False)
    pg.evaluate("iniciarSessao()"); pg.wait_for_function("sync.ligado", timeout=20000)
    pg.evaluate("sincronizar()"); pg.wait_for_function("!sync.rodando")
    # confere no servidor, por outro aparelho
    p2 = b.new_context().new_page(); p2.goto(URL); p2.fill("#lsenha", "senha-de-teste"); p2.click("#lentrar"); p2.wait_for_timeout(1500)
    if p2.is_visible("#modalSync"): p2.locator("#sbtns button").first.click(); p2.wait_for_timeout(800)
    assert p2.evaluate("lerHist().length") == n, (p2.evaluate("lerHist().length"), n)
    ok("internet voltou: as vendas feitas offline chegam ao outro aparelho")

    # 3) sessão desconectada em outro aparelho: aí sim pede a senha
    sid = pg.evaluate("(async()=>{const r=await api('/api/dispositivos');return r.d.dispositivos.find(d=>d.atual).id})()")
    p2.evaluate(f"api('/api/dispositivos/{sid}',{{method:'DELETE'}})"); p2.wait_for_timeout(300)
    pg.reload(); pg.wait_for_timeout(2500)
    assert pg.is_visible("#login") and pg.evaluate("localStorage.getItem('mm_entrou')") is None
    ok("aparelho desconectado pela tela Dispositivos volta a pedir a senha quando há internet")

    # 4) sem 'Manter login' continua pedindo a senha
    c3 = b.new_context(); p3 = c3.new_page(); p3.goto(URL); p3.fill("#lsenha", "senha-de-teste"); p3.click("#lentrar"); p3.wait_for_timeout(1200)
    c3.set_offline(True); p3.reload(wait_until="domcontentloaded"); p3.wait_for_timeout(2000)
    assert p3.is_visible("#login")
    ok("aparelho que entrou SEM 'Manter login' continua pedindo a senha")
    assert not erros, erros
    b.close()
print("\nTESTE SEM INTERNET PASSOU")
