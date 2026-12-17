"""Teste no navegador de verdade (Chrome), clicando e digitando como uma pessoa.
Uso: python testes/navegador.py http://localhost:5058   (servidor ligado com AMBIENTE=dev e senha senha-de-teste)"""
import sys
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000"


def ok(m):
    print("OK -", m)


with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.goto(URL)
    pg.fill("#lsenha", "senha-de-teste"); pg.click("#lentrar"); pg.wait_for_timeout(1500)
    if pg.is_visible("#modalSync"):
        pg.locator("#sbtns button").first.click(); pg.wait_for_timeout(800)
    pg.evaluate("PRODUTOS=[['Fritos',500,10,1,[],0,0,200],['Lata',700,0,1,[],0,1,0]];guardar('mm_prod',PRODUTOS);renderGrid()")

    # 1) fiado lançado hoje, com espaços, sem mexer na hora
    pg.evaluate("ir('fiados')"); pg.fill("#fn", "Celio prefeitura"); pg.click("#fa"); pg.wait_for_timeout(200)
    pg.locator("[data-a]").first.click(); pg.wait_for_timeout(200)
    pg.click("#fad"); pg.keyboard.type("2 monster 2 assados", delay=10)
    pg.click("#fav"); pg.keyboard.type("38,00", delay=10)
    pg.click("#fab"); pg.wait_for_timeout(300)
    compras = pg.evaluate("PESSOAS[0].compras.map(c=>c.desc)")
    assert compras == ["2 monster 2 assados"], (compras, pg.text_content("#famsg"))
    reg = pg.evaluate("lerHist().map(x=>[x.desc,x.dia===chaveDia(new Date()),x.metodo])")
    assert reg == [["2 monster 2 assados", True, "Fiado - Celio prefeitura"]], reg
    ok("fiado de hoje, digitado com espaços, entra na conta e no Registro (antes dava 'data no futuro')")
    assert pg.evaluate("lucroDia(chaveDia(new Date())).bt") == 0
    ok("fiado não entra no total vendido de hoje")

    # 1b) sincronização chega com a conta aberta e muda a ordem da lista (bug que perdia o fiado)
    pg.evaluate("PESSOAS.push({nome:'Aaa outro aparelho',compras:[],pagos:[]});hidratar(clona(leitura()))")
    assert pg.evaluate("PESSOAS[0].nome") == "Aaa outro aparelho"  # a Celio mudou de posição
    pg.fill("#fad", "1 lata"); pg.fill("#fav", "7,00"); pg.click("#fab"); pg.wait_for_timeout(300)
    celio = pg.evaluate("PESSOAS.find(x=>x.nome==='Celio prefeitura').compras.map(c=>c.desc)")
    assert celio == ["2 monster 2 assados", "1 lata"], celio
    assert pg.evaluate("PESSOAS.find(x=>x.nome==='Aaa outro aparelho').compras.length") == 0
    assert "Celio prefeitura" in pg.inner_text("#v-fiados h2")
    ok("fiado lançado depois de uma sincronização vai para a pessoa certa e não se perde")
    pg.evaluate("PESSOAS=PESSOAS.filter(x=>x.nome!=='Aaa outro aparelho');guardar('mm_pessoas',PESSOAS);salvarHist(lerHist().filter(x=>x.desc!=='1 lata'));PESSOAS[0].compras=PESSOAS[0].compras.filter(c=>c.desc!=='1 lata');guardar('mm_pessoas',PESSOAS);renderFiados()")

    # 2) dia futuro continua bloqueado, com aviso visível em vermelho
    amanha = pg.evaluate("(()=>{const d=new Date();d.setDate(d.getDate()+1);return chaveDia(d)})()")
    pg.evaluate(f"document.getElementById('fadt').removeAttribute('max');document.getElementById('fadt').value='{amanha}'")
    pg.fill("#fad", "teste"); pg.fill("#fav", "5,00"); pg.click("#fab"); pg.wait_for_timeout(200)
    msg, estilo = pg.text_content("#famsg"), pg.get_attribute("#famsg", "style") or ""
    assert "futuro" in msg and "bad" in estilo, (msg, estilo, pg.input_value("#fadt"), amanha)
    ok("dia futuro é recusado com aviso em vermelho")

    # 3) pagamento entra no Registro como 'Recebido de'
    pg.locator("details[data-sec=pag] summary").click()
    pg.fill("#fp", "20,00"); pg.click("#fpb"); pg.wait_for_timeout(300)
    rec = pg.evaluate("lerHist().filter(x=>x.recebidoFiado).map(x=>[x.desc,x.total])")
    assert rec == [["Recebido de Celio prefeitura", 2000]], rec
    assert pg.evaluate("lucroDia(chaveDia(new Date())).bt") == 2000
    assert pg.evaluate("saldoCaixa()") == 2000
    ok("pagamento de R$ 20 vira 'Recebido de Celio prefeitura', entra no total do dia e no caixa")

    # 4) trocar o nome mantém o histórico
    pg.locator("details[data-sec=info] summary").click()
    pg.fill("#fi0", "Célio da prefeitura"); pg.click("#fisave"); pg.wait_for_timeout(300)
    assert pg.evaluate("PESSOAS[0].nome") == "Célio da prefeitura"
    assert pg.evaluate("lerHist().every(x=>x.metodo==='Fiado - Célio da prefeitura'||x.desc==='Recebido de Célio da prefeitura')")
    assert pg.evaluate("PESSOAS[0].compras.length") == 1
    ok("nome trocado na conta, no Registro e no caixa, sem perder o histórico")

    # 5) apagar a conta
    pg.locator("details[data-sec=info] summary").click() if not pg.is_visible("#fidel") else None
    pg.click("#fidel"); pg.click("#msim"); pg.wait_for_timeout(300)
    assert pg.evaluate("PESSOAS.length") == 0 and pg.evaluate("lerHist().length") == 0 and pg.evaluate("saldoCaixa()") == 0
    ok("apagar a conta remove a pessoa, os lançamentos dela e o dinheiro do caixa")

    # 6) custo por subdivisão
    pg.evaluate("ir('estoque')")
    pg.locator("[data-sa='1']").click()
    for nome, qtd, custo in (("Coca", "10", "4,00"), ("Pepsi", "10", "3,00")):
        pg.fill("#sn", nome); pg.fill("#sq", qtd); pg.fill("#scu", custo); pg.click("[data-sadd='1']"); pg.wait_for_timeout(150)
    assert pg.evaluate("PRODUTOS[1][4].map(x=>[x.nome,x.qtd,x.custo])") == [["Coca", 10, 400], ["Pepsi", 10, 300]]
    assert pg.evaluate("custoVenda(PRODUTOS[1])") == 350
    pg.fill("[data-sc='1:1']", "2,00"); pg.press("[data-sc='1:1']", "Tab"); pg.wait_for_timeout(150)
    assert pg.evaluate("PRODUTOS[1][4][1].custo") == 200
    ok("subdivisões com custos próprios (Coca 4,00, Pepsi 2,00); média pelo estoque na venda")
    pg.evaluate("cart={1:2};extras=[];metodo='Dinheiro';recebido='14,00';finalizar()")
    assert pg.evaluate("lerHist().slice(-1)[0].custo") == 600
    ok("venda de 2 latas usa o custo médio (3,00 cada)")
    pg.evaluate("registraDesperdicio(1,1,'Coca','caiu')")
    assert pg.evaluate("DESP.slice(-1)[0].valor") == 400
    ok("desperdício de 1 Coca usa o custo da Coca (4,00)")
    # 7) venda no fiado pela tela de pagamento, com a lista mudando de ordem no meio
    pg.evaluate("PESSOAS=[{nome:'Maria',compras:[],pagos:[]}];guardar('mm_pessoas',PESSOAS);ir('catalogo');cart={0:1};extras=[];abrir()")
    pg.locator("[data-met='Fiado']").click(); pg.locator("#fpl [data-p]").first.click()
    pg.evaluate("PESSOAS.push({nome:'Aaa',compras:[],pagos:[]});hidratar(clona(leitura()))")
    pg.click("#fin"); pg.wait_for_timeout(200)
    assert pg.evaluate("PESSOAS.find(x=>x.nome==='Maria').compras.length") == 1
    assert pg.evaluate("PESSOAS.find(x=>x.nome==='Aaa').compras.length") == 0
    assert pg.evaluate("lerHist().slice(-1)[0].metodo") == "Fiado - Maria"
    ok("venda no fiado vai para a pessoa escolhida mesmo se a lista mudar de ordem")
    pg.evaluate("ir('registro')")
    assert "Lucro do dia" in pg.inner_text("#rlista")
    assert not erros, erros
    ok("nenhum erro de JavaScript na página")
    b.close()
print("\nTESTE NO NAVEGADOR PASSOU")
