"""Conflitos entre os dois aparelhos:
- produtos cadastrados ao mesmo tempo (vendas, mesas, apagar venda e pedido continuam no produto certo);
- a mesma conta paga nos dois aparelhos; pagamento desfeito num enquanto o outro edita o gasto;
- recebimento/venda do crediário apagados num aparelho enquanto o outro renomeia a pessoa.
Uso: python testes/conflitos.py http://localhost:5058"""
import sys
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
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    A = entrar(b, "Dono"); B = entrar(b, "Funcionaria")
    A.evaluate("PRODUTOS=[['Fritos',500,50,1,[],0,0,200],['Assados',700,50,1,[],0,1,300]];guardar('mm_prod',PRODUTOS);salvarHist([]);mesas=[];guardar('mm_mesas',mesas)"); sync(A, B)
    # cada um cadastra um produto sem ver o do outro (os dois ficam na posição 2)
    A.evaluate("PRODUTOS.push(['Zebu',900,10,1,[],0,undefined,0]);salvaP()")
    B.evaluate("PRODUTOS.push(['Bolo',1300,10,1,[],0,undefined,0]);salvaP()")
    A.evaluate("cart={2:1};metodo='Pix';finalizar();fim=null")            # A vende 1 Zebu
    B.evaluate("cart={2:2};extras=[];guardarPedido()")                    # B guarda mesa com 2 Bolo
    A.evaluate("cart={0:1,2:1};extras=[]")                                # A começa outro pedido: 1 Fritos + 1 Zebu
    sync(A, B)
    pos = A.evaluate("PRODUTOS.map(p=>p[0])"); print("   ordem depois de sincronizar:", pos)
    assert A.evaluate("Object.entries(cart).map(([i,q])=>PRODUTOS[i][0]+'='+q).sort().join()") == "Fritos=1,Zebu=1"
    ok("pedido em andamento continua com Fritos e Zebu mesmo com a lista mudando de ordem")
    assert A.evaluate("descMesa(mesas[0])") == "2 Bolo" == B.evaluate("descMesa(mesas[0])")
    A.evaluate("cart={};abrirMesa(idMesa(mesas[0]))"); A.wait_for_function("!abrindoMesa")
    assert A.evaluate("Object.entries(cart).map(([i,q])=>PRODUTOS[i][0]+'='+q).join()") == "Bolo=2"
    ok("a mesa guardada no outro aparelho abre com o produto certo (2 Bolo)")
    est = lambda pg, n: pg.evaluate(f"PRODUTOS.find(p=>p[0]==='{n}')[2]")
    sync(A, B); z, bo = est(B, "Zebu"), est(B, "Bolo")
    B.evaluate("apagarVenda(lerHist().findIndex(x=>x.desc==='1 Zebu'))")
    assert est(B, "Zebu") == z + 1 and est(B, "Bolo") == bo
    ok("apagar a venda no outro aparelho devolve o estoque ao produto certo (Zebu, não Bolo)")
    # mesma conta paga nos dois (B sem internet)
    A.evaluate("CONTAS=[{id:'c1',nome:'Luz',dia:5,desde:mesDe(new Date())}];guardar('mm_contas',CONTAS);PAGAS=[];guardar('mm_pagas',PAGAS);GASTOS=[];guardar('mm_gastos',GASTOS)"); sync(A, B)
    paga = lambda pg, pid, v: pg.evaluate(f"(()=>{{const d=new Date();PAGAS.push({{pid:'{pid}',cid:'c1',nome:'Luz',mes:mesDe(d),venc:'05/'+p2(d.getMonth()+1),valor:{v},ts:d.getTime()}});GASTOS.push({{ts:d.getTime(),dia:chaveDia(d),valor:{v},local:'Luz',pid:'{pid}',tipo:'empresa'}});guardar('mm_pagas',PAGAS);guardar('mm_gastos',GASTOS)}})()")
    paga(A, "pa", 20000); A.wait_for_timeout(5); paga(B, "pb", 21000); sync(A, B); sync(A, B)
    for pg in (A, B):
        assert pg.evaluate("PAGAS.length") == 1 and pg.evaluate("PAGAS[0].pid") == "pa"
        assert sorted(pg.evaluate("GASTOS.map(g=>g.valor)")) == [20000, 21000] and pg.evaluate("GASTOS.filter(g=>g.pid).length") == 1
        assert pg.evaluate("GASTOS.some(g=>/paga também/.test(g.local))")
    ok("conta paga nos dois aparelhos: fica um pagamento, o outro valor continua nos Gastos marcado")
    # A desfaz o pagamento enquanto B edita o gasto sem internet
    B.context.set_offline(True)
    A.evaluate("const x=PAGAS[0];PAGAS=[];GASTOS=GASTOS.filter(g=>g.pid!==x.pid);guardar('mm_pagas',PAGAS);guardar('mm_gastos',GASTOS)"); sync(A)
    B.evaluate("const g=GASTOS.find(g=>g.pid);g.ed=Date.now();g.local='Luz editada';guardar('mm_gastos',GASTOS)")
    B.context.set_offline(False); sync(A, B); sync(A, B)
    for pg in (A, B):
        assert pg.evaluate("PAGAS.length") == 0 and pg.evaluate("GASTOS.filter(g=>g.pid).length") == 0, pg.evaluate("JSON.stringify([PAGAS,GASTOS])")
    ok("pagamento desfeito num aparelho e gasto editado no outro: vira gasto comum e a conta fica em aberto")
    # A apaga um recebimento e uma venda do crediário enquanto B (sem internet) renomeia a pessoa
    A.evaluate("PESSOAS=[{id:'celio',nome:'Celio',compras:[],pagos:[]}];guardar('mm_pessoas',PESSOAS);salvarHist([]);criaFiado(PESSOAS[0],'pastel',3000,chaveDia(new Date()),'');criaPagamento(PESSOAS[0],1000,'Dinheiro')")
    sync(A, B); cx = A.evaluate("saldoCaixa()")
    B.context.set_offline(True)
    A.evaluate("apagarVenda(lerHist().findIndex(x=>x.recebidoFiado));apagarVenda(lerHist().findIndex(x=>ehFiado(x)))"); sync(A)
    B.evaluate("renomeiaPessoa(PESSOAS[0],'Celio Prefeitura')")
    B.context.set_offline(False); sync(A, B); sync(A, B)
    for pg in (A, B):
        assert pg.evaluate("lerHist().filter(x=>x.recebidoFiado||ehFiado(x)).length") == 0, pg.evaluate("JSON.stringify(lerHist())")
        assert pg.evaluate("PESSOAS[0].nome") == "Celio Prefeitura" and pg.evaluate("saldo(PESSOAS[0])") == 0
        assert pg.evaluate("saldoCaixa()") == cx - 1000
    ok("venda e recebimento apagados num aparelho enquanto o outro renomeia: não voltam; nome novo fica")
    assert not A.erros and not B.erros, (A.erros, B.erros)
    b.close()
print("PASSOU")
