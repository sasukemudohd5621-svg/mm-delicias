"""Os casos que a exploração da 3.1.0 achou, agora como teste (dois aparelhos no Chrome).
Uso: python testes/exploracao.py http://localhost:5058"""
import sys, json
from playwright.sync_api import sync_playwright
URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000").rstrip("/") + "/"
def ok(m): print("OK -", m)
def entrar(b, nome):
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page(); pg.erros = []; pg.ctx = ctx
    pg.on("pageerror", lambda e: pg.erros.append(str(e)))
    pg.goto(URL); pg.fill("#lsenha", "senha-de-teste"); pg.fill("#lnome", nome); pg.check("#lmanter"); pg.click("#lentrar"); pg.wait_for_timeout(1500)
    return pg
def sync(*pgs):
    for _ in range(2):
        for pg in pgs:
            pg.evaluate("sincronizar()"); pg.wait_for_function("!sync.rodando", timeout=8000)
J = lambda pg, c: pg.evaluate(c)
toast = lambda pg: pg.text_content("#toast") if pg.is_visible("#toast") else ""

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    A = entrar(b, "Dono")
    J(A, """PRODUTOS=[['Fritos',500,40,1,[],0,0,200],['Assados',700,30,1,[],0,1,300],['Lata',700,20,1,[{nome:'Coca',qtd:10,custo:400},{nome:'Pepsi',qtd:10,custo:300}],0,2,350]];guardar('mm_prod',PRODUTOS);
           PESSOAS=[{nome:'Celio prefeitura',compras:[],pagos:[]},{nome:'Maria',compras:[],pagos:[]}];guardar('mm_pessoas',PESSOAS)""")
    if A.is_visible("#modalSync"): A.locator("#sbtns button").first.click()
    A.wait_for_timeout(800); sync(A)
    B = entrar(b, "Funcionária")
    if B.is_visible("#modalSync"): B.locator("#sbtns button").first.click(); B.wait_for_timeout(800)
    sync(A, B)

    # 1) renomear com o outro aparelho sem internet lançando fiado
    B.ctx.set_offline(True)
    J(B, "criaFiado(PESSOAS.find(p=>p.nome==='Celio prefeitura'),'1 Lata',700,chaveDia(new Date()),'')")
    J(A, "renomeiaPessoa(PESSOAS.find(p=>p.nome==='Celio prefeitura'),'Célio da Prefeitura')"); sync(A)
    B.ctx.set_offline(False); sync(B, A)
    for pg in (A, B):
        c = J(pg, "PESSOAS.find(p=>p.nome==='Célio da Prefeitura')")
        assert c and len(c["compras"]) == 1, J(pg, "PESSOAS")
        assert J(pg, "lerHist().find(x=>x.desc==='1 Lata').metodo") == "Fiado - Célio da Prefeitura"
    ok("renomear enquanto o outro aparelho lança fiado sem internet: o fiado fica na conta e o Registro mostra o nome novo")

    # 2) apagar a pessoa enquanto o outro está cobrando
    J(A, "PESSOAS.push({id:novoIdP('Joao'),nome:'Joao',compras:[],pagos:[]});guardar('mm_pessoas',PESSOAS)"); sync(A, B)
    J(B, "ir('catalogo');cart={0:1};extras=[];abrir()"); assert B.inner_text("[data-met='Fiado']") == "Crediário"; B.locator("[data-met='Fiado']").click(); assert "Crediário de quem?" in B.inner_text("body"); B.locator("#fpl [data-p]", has_text="Joao").click()
    J(A, "apagaPessoa(PESSOAS.find(p=>p.nome==='Joao'))"); sync(A, B)
    B.click("#fin"); B.wait_for_timeout(200)
    assert not B.erros, B.erros
    assert "apagada" in toast(B) and not J(B, "lerHist().some(x=>x.metodo==='Fiado - Joao')")
    J(B, "fechar();cart={};extras=[];renderBar()")
    ok("vender no fiado para pessoa apagada no outro aparelho: aviso, sem erro e sem venda órfã")

    # 3) a mesma conta paga nos dois
    J(A, "CONTAS.push({id:'cl',nome:'Luz',freq:'mensal',dia:28,desde:mesDe(new Date()),nao:[]});guardar('mm_contas',CONTAS)"); sync(A, B)
    for pg in (A, B): J(pg, "ir('gastos')"); pg.click("#gcontas"); pg.wait_for_timeout(150); pg.locator("[data-sim]").first.click(); pg.fill("#cv", "200,00")
    B.evaluate("pulsar=async()=>{}")
    for pg in (A, B): pg.locator("[data-ok]").first.click(); pg.click("#tEmp"); pg.wait_for_timeout(800)
    sync(A, B)
    assert J(A, "PAGAS.filter(x=>x.cid==='cl').length") == 1 and J(A, "GASTOS.filter(x=>x.local==='Luz').length") == 1
    assert "já foi paga" in toast(B)
    ok("conta de luz paga nos dois aparelhos: fica paga uma vez e o segundo é avisado")

    # 4) maquininha e gasto editados depois de receber novidades
    J(A, "ir('maq')"); A.locator("[data-u='1']").click(); sync(A, B)
    assert J(B, "MAQ.ativa") == 1
    ok("trocar a maquininha em uso chega ao outro aparelho")

    # 5) estoque zerado avisa
    J(A, "PRODUTOS[1][2]=0;guardar('mm_prod',PRODUTOS);ir('catalogo')"); A.locator(".prod[data-i='1']").click()
    assert "sem estoque" in toast(A); J(A, "cart={};renderGrid();renderBar()")
    ok("produto sem estoque: o app avisa ao tocar")

    # 6) restaurar backup: recuperar o que falta não apaga o que veio depois
    bk = J(A, "textoBackup()")
    J(B, "GASTOS.push({ts:Date.now(),dia:chaveDia(new Date()),valor:5000,local:'Padaria',tipo:'empresa'});guardar('mm_gastos',GASTOS)"); sync(B, A)
    J(A, "GASTOS=GASTOS.filter(g=>g.local!=='Luz');guardar('mm_gastos',GASTOS)")  # some algo depois do backup
    d = json.loads(bk.split("###DADOS###")[1].split("###FIM###")[0])
    J(A, f"ir('backup');recuperar({json.dumps(d)})"); sync(A, B)
    nomes = sorted(J(B, "GASTOS.map(g=>g.local)"))
    assert "Padaria" in nomes and "Luz" in nomes, nomes
    ok("restaurar com 'Recuperar o que falta': o gasto lançado depois do backup fica, e o que sumiu volta")

    # 7) avisos de apagar tudo
    J(A, "ir('registro')"); A.click("#rtd"); assert "TODOS OS APARELHOS" in A.text_content("#mtxt"); A.click("#mnao")
    ok("'Apagar tudo' avisa que vale para todos os aparelhos")

    # 8) pesquisa limpa ao abrir mesa; pedido sobrevive a recarregar
    J(A, "ir('catalogo');cart={1:1};extras=[];guardarPedido()"); A.fill("#bc", "frit"); A.dispatch_event("#bc", "input")
    mid = J(A, "mesas[mesas.length-1].id"); A.locator(f"[data-mid='{mid}']").click(); A.wait_for_function("!abrindoMesa")
    assert A.locator(".prod.on").count() == 1
    ok("abrir mesa com pesquisa ativa: a pesquisa é limpa e o item aparece")
    A.reload(); A.wait_for_timeout(1500)
    assert J(A, "itens()") == 1
    ok("pedido em andamento continua depois de recarregar o app")
    J(A, "cart={};extras=[];renderGrid();renderBar()")

    # 9) Atualizar agora sem internet
    A.ctx.set_offline(True); J(A, "atualizarApp()"); A.wait_for_timeout(800)
    assert "Sem internet" in toast(A) and A.locator("#grid").count() == 1
    A.ctx.set_offline(False)
    ok("'Atualizar agora' sem internet: avisa e o app continua aberto")

    # 10) tutorial
    J(A, "ir('tutorial')"); assert A.locator(".tut").count() >= 15
    A.fill("#tq", "troco"); A.dispatch_event("#tq", "input")
    assert 0 < A.locator(".tut").count() < 5 and "troco" in A.inner_text("#tlista").lower()
    ok("aba Tutorial abre com todas as seções e a pesquisa encontra 'troco'")
    for pg in (A, B): assert not pg.erros, pg.erros
    ok("nenhum erro de JavaScript")
    b.close()
print("\nTESTE DA EXPLORAÇÃO PASSOU")
