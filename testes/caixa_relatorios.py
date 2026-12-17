"""Versão 3.2.0: fiado pago no cartão (débito/crédito com taxa), abertura e fim do dia no caixa, relatórios.
Uso: python testes/caixa_relatorios.py http://localhost:5058   (servidor em modo de teste, senha senha-de-teste)"""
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
P = lambda n: f"PESSOAS.find(p=>p.nome==={json.dumps(n)})"

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    A = entrar(b, "Dono"); J = A.evaluate
    J("""PRODUTOS=[['Fritos',500,40,1,[],0,0,200],['Lata',700,20,1,[],0,1,300]];guardar('mm_prod',PRODUTOS);
       PESSOAS=[];guardar('mm_pessoas',PESSOAS);salvarHist([]);GASTOS=[];guardar('mm_gastos',GASTOS);
       CAIXA=[];guardar('mm_caixa',CAIXA);CONTAGENS=[];guardar('mm_contagens',CONTAGENS);DESP=[];guardar('mm_desp',DESP);
       MAQ={ativa:0,lista:[{nome:'Ton',conta:'Nubank',deb:1.5,cred:3.2,extra:0.5}]};guardar('mm_maq',MAQ)""")
    sync(A)
    hoje = J("chaveDia(new Date())")

    # ---------------- 1. fiado pago no cartão ----------------
    J("ir('fiados')"); A.fill("#fn", "Celio"); A.click("#fa")
    J(f"aberta={P('Celio').replace('find','findIndex')};abertaK=idP({P('Celio')});renderFiados()")
    A.fill("#fad", "lanches"); A.fill("#fav", "100,00"); A.click("#fab"); A.wait_for_timeout(100)
    opcoes = A.eval_on_selector_all("#ff option", "os=>os.map(o=>o.value)")
    assert opcoes == ["Dinheiro", "Pix", "Cartão Débito", "Cartão Crédito", "Outro"], opcoes
    A.locator("details[data-sec=pag] summary").click()
    A.fill("#fp", "40,00"); A.select_option("#ff", "Cartão Crédito"); A.click("#fpb"); A.wait_for_timeout(100)
    assert "3,7%" in A.text_content("#fpmsg") and "R$ 38,52" in A.text_content("#fpmsg"), A.text_content("#fpmsg")
    e = J("lerHist().find(x=>x.recebidoFiado&&x.metodo==='Cartão Crédito')")
    assert e["maq"] == "Ton" and e["taxa"] == 3.7 and e["liquido"] == 3852 and e["conta"] == "Nubank", e
    A.fill("#fp", "20,00"); A.select_option("#ff", "Cartão Débito"); A.click("#fpb"); A.wait_for_timeout(100)
    e2 = J("lerHist().find(x=>x.recebidoFiado&&x.metodo==='Cartão Débito')")
    assert e2["taxa"] == 2 and e2["liquido"] == 1960, e2
    assert J("saldoCaixa()") == 0, "cartão não entra no caixa"
    assert J(f"saldo({P('Celio')})") == 4000
    c = J(f"calcVendas(lerHist().filter(x=>x.dia==='{hoje}'))")
    assert c["bt"] == 6000 and c["tx"] == 148 + 40 and c["rec"] == 6000, c
    assert "Ton" in A.inner_text("#fhl") and "taxa 3,7%" in A.inner_text("#fhl")
    ok("fiado: Débito e Crédito descontam a taxa da maquininha (3,7% de R$ 40 = líquido R$ 38,52) e não entram no caixa")
    J("ir('registro')"); t = A.inner_text("#rlista")
    assert "Ton (Nubank), taxa 3,7%" in t and "Líquido R$ 38,52" in t and "−R$ 1,88" in t, t
    ok("Registro mostra a maquininha, a taxa e o líquido do recebimento; taxas do dia = R$ 1,88")
    # o nome na tela é Crediário (os dados continuam "Fiado")
    J("criaFiado(PESSOAS.find(p=>p.nome==='Celio'),'pastel',500,chaveDia(new Date()),'');ir('registro')")
    assert "Crediário - Celio" in A.inner_text("#rlista") and "Fiado - Celio" not in A.inner_text("#rlista")
    menu = J("MENU.map(m=>m[1])"); assert "Crediário" in menu and "Fiados" not in menu
    ok("na tela aparece Crediário no Registro e no menu")

    # segundo aparelho recebe o pagamento com a maquininha; apagar a linha não quebra nada
    B = entrar(b, "Funcionaria"); sync(A, B)
    pg = B.evaluate(f"{P('Celio')}.pagos.find(x=>x.forma==='Cartão Crédito')")
    assert pg["maq"] == "Ton" and pg["taxa"] == 3.7, pg
    assert B.evaluate("lerHist().filter(x=>x.recebidoFiado).length") == 2
    J("salvarHist(lerHist().filter(x=>!(x.recebidoFiado&&x.metodo==='Cartão Crédito')));migraRecebidos()")
    e3 = J("lerHist().find(x=>x.recebidoFiado&&x.metodo==='Cartão Crédito')")
    assert e3 and e3["liquido"] == 3852, e3
    sync(A, B)
    assert B.evaluate("lerHist().filter(x=>x.recebidoFiado).length") == 2
    ok("outro aparelho recebe o pagamento com a taxa; recriar a linha do Registro mantém a taxa")

    # ---------------- 2. caixa: início e fim do dia ----------------
    J("ir('caixa')")
    assert "Dia ainda não aberto" in A.inner_text("#v-caixa")
    J("contagem={10000:1,2000:3,500:2,100:4};listaContagem()")  # 100 + 60 + 10 + 4 = 174
    A.click("#cxabre"); assert "R$ 174,00" in A.text_content("#mtxt"); A.click("#msim"); A.wait_for_timeout(100)
    assert J("saldoCaixa()") == 17400
    t = A.inner_text("#v-caixa")
    assert "Dia aberto às" in t and "com R$ 174,00" in t and "1x R$ 100,00, 3x R$ 20,00, 2x R$ 5,00, 4x R$ 1,00" in t, t
    ok("abrir o dia com a contagem: saldo R$ 174,00 e as notas e moedas aparecem em 'Hoje'")
    # movimentos do dia
    J("movCaixa('venda',2500,'2 Fritos',{recebido:5000,troco:2500})")
    J(f"criaPagamento({P('Celio')},1000,'Dinheiro')")
    A.fill("#cxv", "30,00"); A.fill("#cxm", "troco do banco"); A.click("[data-cx=adicionar]")
    A.fill("#cxv", "15,00"); A.fill("#cxm", "gás"); A.click("[data-cx=retirar]")
    esperado = 17400 + 2500 + 1000 + 3000 - 1500
    r = J(f"resumoCaixaDia('{hoje}')")
    assert r["esperado"] == esperado == J("saldoCaixa()") and r["vendas"] == 2500 and r["fiado"] == 1000 and r["retirado"] == 1500, r
    t = A.inner_text("#v-caixa .resumo")
    assert "+ Vendas em dinheiro" in t and "− Retirado" in t and "Deveria ter agora" in t and "R$ 224,00" in t, t
    ok("resumo do dia: início + vendas + fiado + adicionado − retirado = R$ 224,00 (igual ao saldo)")
    # finalizar com R$ 2 a menos
    J("contagem={10000:2,2000:1,200:1};listaContagem()")  # 200 + 20 + 2 = 222
    A.click("#cxfim"); assert "falta de R$ 2,00" in A.text_content("#mtxt"); A.click("#msim"); A.wait_for_timeout(150)
    t = A.inner_text("#v-caixa")
    assert "Antes e depois" in t and "Faltou" in t and "R$ 2,00" in t and "Contado no fim" in t, t
    tab = A.inner_text("table.cmp")
    for frag in ("100,00 nota\t1\t2\t+1\t+100,00", "20,00 nota\t3\t1\t-2\t−40,00", "1,00 moeda\t4\t0\t-4\t−4,00", "Total\t174,00 → 222,00\t+48,00"):
        assert frag in tab, (frag, tab)
    assert J("saldoCaixa()") == esperado, "finalizar não muda o saldo sozinho"
    ok("finalizar o dia mostra antes e depois por nota/moeda e a falta de R$ 2,00, sem mexer no saldo")
    A.click("#cxacerta"); A.click("#msim"); A.wait_for_timeout(100)
    assert J("saldoCaixa()") == 22200 and J("CAIXA.filter(m=>m.tipo==='ajuste').length") == 1
    assert not A.is_visible("#cxacerta") and "foi acertado" in A.inner_text("#v-caixa")
    J("acertaFechamento(CONTAGENS.find(c=>c.tipo==='fechamento').id)"); assert J("CAIXA.filter(m=>m.tipo==='ajuste').length") == 1
    ok("acertar o caixa para o contado lança um 'Acerto do caixa' uma vez só")
    A.click("#cxvolta"); t = A.inner_text("#v-caixa")
    assert "Dia finalizado às" in t and "Acerto do caixa" in t
    # dia anterior aparece na lista e abre a comparação
    J("""const d=new Date();d.setDate(d.getDate()-1);const k=chaveDia(d),t0=new Date(d.getFullYear(),d.getMonth(),d.getDate(),8).getTime();
       CAIXA.unshift({id:'mx1',ts:t0,dia:k,tipo:'inicial',valor:5000,alvo:5000,motivo:''},{id:'mx2',ts:t0+3600e3,dia:k,tipo:'venda',valor:700,motivo:'1 Lata'});
       CONTAGENS.unshift({id:'cx1',ts:t0+9*3600e3,dia:k,qtds:{5000:1,500:1,200:1},total:5700,esperado:5700,tipo:'fechamento'});
       guardar('mm_caixa',CAIXA);guardar('mm_contagens',CONTAGENS);renderCaixa()""")
    assert "contado R$ 57,00 - conferiu" in A.inner_text("#v-caixa")
    A.click("[data-cxd]"); t = A.inner_text("#v-caixa")
    assert "Confere" in t and "aberto sem contar" in t and "–" in A.inner_text("table.cmp"), t
    assert not A.is_visible("#cxacerta")
    A.click("#cxvolta")
    ok("dias anteriores: lista com o resultado e comparação (dia aberto sem contar as notas mostra –)")
    sync(A, B)
    assert B.evaluate(f"resumoCaixaDia('{hoje}').fech.total") == 22200 and B.evaluate("saldoCaixa()") == J("saldoCaixa()")
    assert B.evaluate(f"inicioDoDia('{hoje}').qtds[10000]") == 1
    ok("abertura e fim do dia chegam no outro aparelho")

    # ---------------- 3. relatórios ----------------
    J("""const h=lerHist();const add=(dia,hora,o)=>{const [a,m,d]=dia.split('-').map(Number);const ts=new Date(a,m-1,d,hora).getTime();h.push({ts,dia,linha:'x',...o})};
       const d0=new Date(),k=n=>{const x=new Date(d0);x.setDate(x.getDate()-n);return chaveDia(x)};
       add(k(0),9,{desc:'2 Fritos, 1 Lata',total:1700,metodo:'Dinheiro',it:{0:2,1:1},custo:700});
       add(k(0),10,{desc:'3 Fritos',total:1500,metodo:'Pix',it:{0:3},custo:600});
       add(k(0),11,{desc:'1 Lata',total:700,metodo:'Consumo pessoal',it:{1:1},custo:300,consumo:true});
       add(k(0),12,{desc:'1 Fritos',total:500,metodo:'Fiado - Celio',it:{0:1},custo:200,pid:'celio'});
       h.sort((a,b)=>a.ts-b.ts);salvarHist(h);
       GASTOS.push({ts:Date.now()-1000,dia:k(0),valor:5000,local:'Mercado',tipo:'empresa'},{ts:Date.now()-2000,dia:k(0),valor:1000,local:'Farmácia',tipo:'pessoal'});guardar('mm_gastos',GASTOS);
       DESP.push({id:'w1',ts:Date.now()-3000,dia:k(0),pid:'p-fritos',nome:'Fritos',sub:'',qtd:1,unit:200,valor:200,motivo:'caiu'});guardar('mm_desp',DESP)""")
    r = J("relatorio('dia',chaveDia(new Date()))")
    # vendas do dia: 1700 + 1500 + recebimentos 4000 + 2000 + 1000 (dinheiro) = 10200
    assert r["c"]["bt"] == 10200 and r["nVendas"] == 2 and r["ticket"] == 1600 and r["c"]["fi"] == 10000 + 500 + 500, r["c"]
    assert r["formas"]["Dinheiro"]["total"] == 2700 and r["formas"]["Pix"]["total"] == 1500 and r["formas"]["Cartão Crédito"]["taxa"] == 148
    assert dict(r["produtos"]) == {"Fritos": 6, "Lata": 1}, r["produtos"]  # consumo pessoal não conta
    assert r["gastos"]["empresa"] == 5000 and r["gastos"]["pessoal"] == 1000 and r["dp"] == 200
    assert r["lucro"] == r["c"]["lv"] - 300 - 200 and r["sobra"] == r["liquido"] - 5000
    ok("relatório do dia: total, ticket médio, formas de pagamento, produtos (sem consumo), gastos e lucro conferem")
    J("ir('registro')"); A.click("#rrel"); t = A.inner_text("#v-registro")
    for frag in ("Relatório", "Por forma de pagamento", "Cartão Crédito", "Produtos mais vendidos", "Fritos", "Gastos", "Da empresa", "Caixa (dinheiro)", "Faltou"):
        assert frag in t, (frag, t)
    assert A.is_disabled("#rprox")
    A.click("[data-rt=semana]"); t = A.inner_text("#v-registro")
    assert "Semana de" in t and "Dia a dia" in t
    sem = J("periodo('semana',chaveDia(new Date()))"); assert J(f"deChave('{sem['ini']}').getDay()") == 1 and J(f"deChave('{sem['fim']}').getDay()") == 0
    A.click("[data-rt=mes]"); t = A.inner_text("#v-registro")
    assert " de 20" in t.split("\n")[3] or "de 20" in t
    nome = A.inner_text(".rnav b"); A.click("#rant"); assert A.inner_text(".rnav b") != nome; A.click("#rprox"); assert A.inner_text(".rnav b") == nome
    ok("telas de dia, semana (segunda a domingo) e mês, com navegação; não deixa ir para o futuro")
    assert J("andaPeriodo('mes','2026-01-31',1)") == "2026-02-01" and J("periodo('mes','2026-02-10')") == {"ini": "2026-02-01", "fim": "2026-02-28"}
    assert J("periodo('semana','2026-11-08')") == {"ini": "2026-11-02", "fim": "2026-11-08"}  # domingo fica na semana que começou na segunda
    ok("datas: 31/jan + 1 mês = fevereiro; fevereiro termina dia 28; domingo pertence à semana anterior")
    with A.expect_download() as dl: A.click("#rbaixa")
    txt = open(dl.value.path(), encoding="utf-8").read()
    assert dl.value.suggested_filename.startswith("relatorio-mes-") and "RELATÓRIO DO MÊS" in txt and "PRODUTOS MAIS VENDIDOS" in txt and "DIA A DIA" in txt
    A.click("[data-rt=dia]")
    with A.expect_download() as dl: A.click("#rbaixa")
    txt = open(dl.value.path(), encoding="utf-8").read()
    assert "CAIXA (DINHEIRO)" in txt and "Faltou: R$ 2,00" in txt and "Cartão Crédito (1): R$ 40,00 (taxa -R$ 1,48)" in txt, txt
    ok("relatório baixa em TXT (dia com caixa; mês com dia a dia)")
    J("relat={tipo:'dia',ref:'2020-01-01'};renderRegistro()"); assert "Nada registrado" in A.inner_text("#v-registro")
    A.click("#rvolta"); assert A.is_visible("#rlista")
    J("ir('caixa')"); J("ir('registro')"); assert A.is_visible("#rlista")
    ok("período vazio avisa; Voltar e trocar de tela fecham o relatório")
    assert not A.erros and not B.erros, (A.erros, B.erros)
    ok("nenhum erro de JavaScript nos dois aparelhos")
    b.close()
print("PASSOU")
