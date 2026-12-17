"""Bateria de fiados: um aparelho (tela) e dois aparelhos (com e sem internet).
Uso: python testes/fiados.py http://localhost:5058"""
import sys, json
from playwright.sync_api import sync_playwright
URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000").rstrip("/") + "/"
def ok(m): print("OK -", m)
def entrar(b, nome, manter=True):
    ctx = b.new_context(viewport={"width": 390, "height": 844}); pg = ctx.new_page(); pg.erros = []; pg.ctx = ctx
    pg.on("pageerror", lambda e: pg.erros.append(str(e)))
    pg.goto(URL); pg.fill("#lsenha", "senha-de-teste"); pg.fill("#lnome", nome)
    if manter: pg.check("#lmanter")
    pg.click("#lentrar"); pg.wait_for_timeout(1500)
    if pg.is_visible("#modalSync"): pg.locator("#sbtns button").first.click(); pg.wait_for_timeout(800)
    pg.evaluate("pulsar=async()=>{}")  # sincroniza quando o teste mandar
    return pg
def sync(*pgs):
    for _ in range(2):
        for pg in pgs:
            pg.evaluate("sincronizar()"); pg.wait_for_function("!sync.rodando", timeout=8000)
P = lambda n: f"PESSOAS.find(p=>p.nome==={json.dumps(n)})"

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    A = entrar(b, "Dono"); J = A.evaluate
    J("PRODUTOS=[['Fritos',500,40,1,[],0,0,200]];guardar('mm_prod',PRODUTOS);PESSOAS=[];guardar('mm_pessoas',PESSOAS)"); sync(A)
    def abre(nome):
        J(f"ir('fiados');aberta={P(nome).replace('find','findIndex')};abertaK=idP({P(nome)});renderFiados()")
    def secao(nome):
        d = A.locator(f"details[data-sec={nome}]")
        if d.evaluate("e=>!e.open"): d.locator("summary").click()
    def lanca(desc, valor, data=None, hora=None):
        A.fill("#fad", desc); A.fill("#fav", valor)
        if data: A.evaluate(f"document.getElementById('fadt').value='{data}'")
        if hora is not None: A.fill("#fah", hora)
        A.click("#fab"); A.wait_for_timeout(100); return A.text_content("#famsg")
    saldo = lambda n: J(f"saldo({P(n)})")

    # ---------------- um aparelho ----------------
    J("ir('fiados')"); A.fill("#fn", "Celio"); A.click("#fa"); A.fill("#fn", "célio"); A.click("#fa"); A.fill("#fn", "   "); A.click("#fa")
    assert J("PESSOAS.length") == 1 and J("idP(PESSOAS[0])") == "celio"
    ok("cadastro: nome vazio e 'célio' repetido são recusados; identificador pelo nome")
    abre("Celio")
    for v, c in (("12,5", 1250), ("1.234,56", 123456), ("R$ 3,00", 300), ("0,99", 99)):
        a0 = saldo("Celio"); lanca("teste " + v, v); assert saldo("Celio") - a0 == c, v
    for v in ("", "abc", "0", "-5"):
        a0 = J(f"{P('Celio')}.compras.length"); lanca("inválido", v); assert J(f"{P('Celio')}.compras.length") == a0, v
    ok("valores certos somam exato; vazio, 'abc', '0' e '-5' são recusados")
    hoje = J("chaveDia(new Date())")
    lanca("de agora", "2,00")
    assert J("lerHist().find(x=>x.desc==='de agora').dia") == hoje
    m = lanca("caderno", "10,00", "2026-03-15", "09:00")
    assert J("lerHist().find(x=>x.desc==='caderno').dia") == "2026-03-15", m
    ok("fiado de hoje (hora atual) e do caderno (15/03) vão para o Registro na data certa")
    # pagar a mais
    secao("pag"); dev = saldo("Celio"); A.fill("#fp", f"{(dev+5000)/100:.2f}".replace(".", ",")); A.select_option("#ff", "Pix"); A.click("#fpb")
    assert A.is_visible("#modal") and "crédito" in A.text_content("#mtxt"); A.click("#msim"); A.wait_for_timeout(100)
    assert saldo("Celio") == -5000 and "crédito" in A.inner_text("#v-fiados .res").lower() and "R$ 50,00" in A.inner_text("#v-fiados .res")
    J("ir('fiados')"); assert "Crédito R$ 50,00" in A.inner_text("#flista")
    ok("pagar a mais pergunta antes e o crédito de R$ 50 aparece na conta e na lista")
    # compra do caixa removida da conta sai do Registro e devolve o estoque
    J("ir('catalogo');cart={0:2};extras=[];abrir()"); A.locator("[data-met='Fiado']").click(); A.locator("#fpl [data-p]").first.click(); A.click("#fin"); A.click("#nova")
    assert J("PRODUTOS[0][2]") == 38, J("PRODUTOS[0]")
    abre("Celio"); k = J(f"{P('Celio')}.compras.findIndex(c=>c.desc==='2 Fritos')")
    A.locator(f"[data-rm='c{k}']").click(); t = A.text_content("#mtxt"); assert "estoque" in t, t; A.click("#msim"); A.wait_for_timeout(100)
    assert not J("lerHist().some(x=>x.desc==='2 Fritos')") and J("PRODUTOS[0][2]") == 40, (J("lerHist().filter(x=>x.desc==='2 Fritos')"), J("PRODUTOS[0]"))
    ok("remover da conta uma compra do caixa tira do Registro e o estoque volta")
    # link Ligar
    abre("Celio"); secao("info"); A.fill("#fi1", "(15) 99876-5432"); A.click("#fisave"); A.wait_for_timeout(100)
    assert A.get_attribute("a[href^='tel:']", "href") == "tel:15998765432"
    ok("link Ligar com o número certo (tel:15998765432)")

    # ---------------- dois aparelhos ----------------
    sync(A)
    B = entrar(b, "Funcionária"); JB = B.evaluate; sync(A, B)
    # mesmo minuto, pela tela
    for pg, d, v in ((A, "2 coxinhas", "10,00"), (B, "1 bolo", "7,00")):
        pg.evaluate(f"ir('fiados');aberta={P('Celio').replace('find','findIndex')};abertaK=idP({P('Celio')});renderFiados()")
        pg.fill("#fad", d); pg.fill("#fav", v); pg.click("#fab"); pg.wait_for_timeout(100)
    sync(A, B)
    for pg in (A, B):
        descs = pg.evaluate(f"{P('Celio')}.compras.map(c=>c.desc)")
        assert "2 coxinhas" in descs and "1 bolo" in descs, descs
        assert pg.evaluate("lerHist().filter(x=>x.desc==='2 coxinhas'||x.desc==='1 bolo').length") == 2
    ok("dois aparelhos lançando fiado no mesmo minuto: os dois lançamentos ficam (antes um sumia)")
    # pagamentos ao mesmo tempo
    s0, cx0 = saldo("Celio"), J("saldoCaixa()")
    J(f"criaPagamento({P('Celio')},500,'Dinheiro','')"); JB(f"criaPagamento({P('Celio')},300,'Dinheiro','')"); sync(A, B)
    assert saldo("Celio") == s0 - 800 == JB(f"saldo({P('Celio')})") and J("saldoCaixa()") == cx0 + 800 == JB("saldoCaixa()")
    ok("pagamentos ao mesmo tempo nos dois: os dois contam, no saldo e no caixa")
    # mesma pessoa cadastrada nos dois, sem sincronizar
    J("PESSOAS.push({id:novoIdP('Maria'),nome:'Maria',compras:[],pagos:[]});guardar('mm_pessoas',PESSOAS)")
    JB("PESSOAS.push({id:novoIdP('Maria'),nome:'Maria',compras:[],pagos:[]});guardar('mm_pessoas',PESSOAS)")
    J(f"criaFiado({P('Maria')},'pastel',500,'{hoje}','')"); JB(f"criaFiado({P('Maria')},'refri',400,'{hoje}','')"); sync(A, B)
    for pg in (A, B):
        assert pg.evaluate("PESSOAS.filter(p=>p.nome==='Maria').map(p=>saldo(p))") == [900]
    ok("'Maria' cadastrada nos dois aparelhos ao mesmo tempo vira uma conta só, com R$ 9,00")
    # apagar enquanto o outro, sem internet, recebe pagamento / lança fiado
    J("PESSOAS.push({id:novoIdP('Joao'),nome:'Joao',compras:[],pagos:[]});guardar('mm_pessoas',PESSOAS)")
    J(f"criaFiado({P('Joao')},'x',2000,'{hoje}','')"); sync(A, B)
    B.ctx.set_offline(True)
    JB(f"criaPagamento({P('Joao')},1000,'Dinheiro','')"); JB(f"criaFiado({P('Joao')},'coxinha',600,'{hoje}','')")
    J(f"apagaPessoa({P('Joao')})"); sync(A)
    B.ctx.set_offline(False); sync(B, A); sync(A, B)
    for pg in (A, B):
        j = pg.evaluate(P("Joao"))
        assert j and len(j["compras"]) == 1 and len(j["pagos"]) == 1 and "recriada" in j["info"]["obs"], j
    ok("pessoa apagada enquanto o outro aparelho lançava sem internet: a conta volta com o que foi lançado depois, e avisa nas observações")
    # editar o mesmo lançamento nos dois
    J("PESSOAS.push({id:novoIdP('Ana'),nome:'Ana',compras:[],pagos:[]});guardar('mm_pessoas',PESSOAS)")
    J(f"criaFiado({P('Ana')},'caderno ana',1000,'2026-08-10','10:00')"); sync(A, B)
    J(f"editaFiado({P('Ana')},0,'caderno ana',1000,'2026-08-11','10:00')")
    JB(f"editaFiado({P('Ana')},0,'caderno ana',1500,'2026-08-10','10:00')")
    sync(A, B)
    for pg in (A, B):
        c = pg.evaluate(f"{P('Ana')}.compras.map(c=>chaveDia(new Date(c.ts))+' '+c.total)")
        r = pg.evaluate("lerHist().filter(x=>x.desc==='caderno ana').map(x=>x.dia+' '+x.total)")
        assert c == ["2026-08-11 1500"] and r == ["2026-08-11 1500"], (c, r)
    ok("dono muda a data e funcionária muda o valor do mesmo lançamento: fica um só, com as duas mudanças")
    # renomear com o outro sem internet
    J("PESSOAS.push({id:novoIdP('Rita'),nome:'Rita',compras:[],pagos:[]});guardar('mm_pessoas',PESSOAS)"); sync(A, B)
    B.ctx.set_offline(True); JB(f"criaFiado({P('Rita')},'bolo rita',2500,'{hoje}','')"); JB(f"criaPagamento({P('Rita')},1000,'Pix','')")
    J(f"renomeiaPessoa({P('Rita')},'Rita da escola')"); sync(A)
    B.ctx.set_offline(False); sync(B, A)
    for pg in (A, B):
        assert pg.evaluate(f"saldo({P('Rita da escola')})") == 1500 and pg.evaluate("lerHist().find(x=>x.desc==='bolo rita').metodo") == "Fiado - Rita da escola"
    ok("renomear com o outro aparelho sem internet: fiado e pagamento ficam na conta com o nome novo")
    # dados antigos (3.0.0): pessoa sem identificador
    J("""PESSOAS.push({nome:'Velho Cliente',compras:[{ts:1760000000000,desc:'antigo',total:800}],pagos:[]});guardar('mm_pessoas',PESSOAS);
         const h=lerHist();h.push({ts:1760000000000,dia:chaveDia(new Date(1760000000000)),linha:'x | antigo | R$ 8,00 | Fiado - Velho Cliente',desc:'antigo',total:800,metodo:'Fiado - Velho Cliente',it:{0:1},custo:200});salvarHist(h)""")
    sync(A, B); JB(f"renomeiaPessoa({P('Velho Cliente')},'Cliente Antigo')"); JB(f"criaPagamento({P('Cliente Antigo')},300,'Pix','')"); sync(B, A)
    assert J(f"saldo({P('Cliente Antigo')})") == 500 and J("lerHist().find(x=>x.desc==='antigo').metodo") == "Fiado - Cliente Antigo"
    ok("cliente da versão antiga: renomear e pagar funcionam nos dois aparelhos")
    sync(A, B)
    assert J("PESSOAS.map(p=>p.nome+':'+saldo(p)).sort()") == JB("PESSOAS.map(p=>p.nome+':'+saldo(p)).sort()") and J("saldoCaixa()") == JB("saldoCaixa()")
    ok("no final, os dois aparelhos têm os mesmos saldos de cada pessoa e o mesmo caixa")
    assert not A.erros and not B.erros, (A.erros, B.erros)
    ok("nenhum erro de JavaScript")
    b.close()
print("\nTESTE DE FIADOS PASSOU")
