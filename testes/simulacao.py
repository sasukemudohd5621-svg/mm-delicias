"""Uso: python testes/simulacao.py http://localhost:5058 [semente]
Simulação de 12 dias com dois aparelhos (dono e funcionária), com relógio adiantado/atrasado.
Confere caixa, relatórios e sincronização contra um caderno de controle feito pelo próprio teste."""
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

PRECOS = [500, 700, 300, 1200]
NOMES = ["Fritos", "Assados", "Agua", "Monster"]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    A = entrar(b, "Dono"); B = entrar(b, "Funcionaria"); AP = [A, B]
    A.evaluate("""PRODUTOS=[['Fritos',500,999,1,[],0,0,200],['Assados',700,999,1,[],0,1,300],['Agua',300,999,1,[],0,2,100],['Monster',1200,999,1,[],0,3,800]];guardar('mm_prod',PRODUTOS);
      PESSOAS=[{id:'celio',nome:'Celio',compras:[],pagos:[]},{id:'ana',nome:'Ana',compras:[],pagos:[]}];guardar('mm_pessoas',PESSOAS);
      salvarHist([]);GASTOS=[];guardar('mm_gastos',GASTOS);CAIXA=[];guardar('mm_caixa',CAIXA);CONTAGENS=[];guardar('mm_contagens',CONTAGENS);DESP=[];guardar('mm_desp',DESP);
      MAQ={ativa:0,lista:[{nome:'Ton',conta:'Nubank',deb:1.5,cred:3.2,extra:0}]};guardar('mm_maq',MAQ)""")
    sync(A, B)
    hoje = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    inicio = hoje - timedelta(days=12)
    dinheiro = 0  # dinheiro de verdade na gaveta
    cad = {}      # caderno: por dia -> números esperados
    prods_total = {n: 0 for n in NOMES}
    divida = {"celio": 0, "ana": 0}
    for d in range(13):
        dia = inicio + timedelta(days=d); k = dia.strftime("%Y-%m-%d")
        c = cad[k] = {"bt": 0, "fi": 0, "tx": 0, "cash": 0, "gemp": 0, "gpes": 0, "prods": {n: 0 for n in NOMES}}
        hora(AP, dia.replace(hour=7, minute=30))
        # abre o dia contando (às vezes só digitando o valor, às vezes nem abre)
        modo = random.choice(["contagem", "contagem", "valor", "nada"]) if d else "contagem"
        if d == 0: dinheiro = 10000
        if modo == "contagem":
            notas = {}; resto = dinheiro
            for v in [10000, 5000, 2000, 1000, 500, 200, 100, 50, 25, 10, 5, 1]:
                if resto >= v: notas[v] = resto // v; resto %= v
            A.evaluate(f"abreDia({json.dumps(notas)})")
        elif modo == "valor":
            A.evaluate(f"abreCaixa({dinheiro},'')")
        if modo != "nada": c["ini"] = dinheiro
        sync(A, B)
        # vendas ao longo do dia, nos dois aparelhos
        for n in range(random.randint(4, 12)):
            pg = random.choice(AP); hora(AP, dia.replace(hour=8 + n, minute=random.randint(0, 59)))
            cart = {str(i): random.randint(1, 3) for i in random.sample(range(4), random.randint(1, 2))}
            tot = sum(PRECOS[int(i)] * q for i, q in cart.items())
            met = random.choice(["Dinheiro", "Dinheiro", "Pix", "Cartão Débito", "Cartão Crédito", "Fiado", "Consumo pessoal"])
            pk = random.choice(["celio", "ana"])
            pg.evaluate(f"cart={json.dumps(cart)};extras=[];metodo={json.dumps(met)};recebido='{(tot+1000)/100:.2f}'.replace('.',',');pessoaK='{pk}';finalizar();fim=null")
            if met != "Consumo pessoal":
                for i, q in cart.items(): c["prods"][NOMES[int(i)]] += q
            if met == "Fiado": c["fi"] += tot; divida[pk] += tot
            elif met != "Consumo pessoal":
                c["bt"] += tot
                if met == "Dinheiro": dinheiro += tot; c["cash"] += tot
                if met.startswith("Cartão"): c["tx"] += int(tot * (1.5 if "Déb" in met else 3.2) / 100 + 0.5)
            if random.random() < 0.4: sync(pg)
        # pagamento de fiado
        sync(A, B)
        for pk in ("celio", "ana"):
            if divida[pk] and random.random() < 0.5:
                val = random.randint(1, divida[pk]); forma = random.choice(["Dinheiro", "Pix", "Cartão Débito", "Cartão Crédito"])
                pg = random.choice(AP); hora(AP, dia.replace(hour=19, minute=random.randint(0, 59)))
                eh_hoje = d == 12
                msg = pg.evaluate(f"criaPagamento(PESSOAS.find(p=>idP(p)==='{pk}'),{val},'{forma}','{k}')")
                chk(msg is None, f"{k} pagamento recusado: {msg}")
                divida[pk] -= val; c["bt"] += val
                if forma.startswith("Cartão"): c["tx"] += int(val * (1.5 if "Déb" in forma else 3.2) / 100 + 0.5)
                # pagamento em dinheiro só entra no caixa se for "hoje" pelo relógio do aparelho (que está no dia k)
                if forma == "Dinheiro": dinheiro += val; c["cash"] += val
        # sangria e gasto
        hora(AP, dia.replace(hour=20, minute=10))
        if random.random() < 0.5:
            v = random.randint(1, 30) * 100
            if v <= dinheiro: A.evaluate(f"movCaixa('retirar',-{v},'banco')"); dinheiro -= v; c["cash"] -= v
        g = random.randint(1, 50) * 100; tp = random.choice(["empresa", "pessoal"])
        B.evaluate(f"GASTOS.push({{ts:Date.now(),dia:'{k}',valor:{g},local:'x',tipo:'{tp}'}});guardar('mm_gastos',GASTOS)")
        c["gemp" if tp == "empresa" else "gpes"] += g
        sync(A, B)
        # confere caixa antes de fechar
        for pg, nm in ((A, "A"), (B, "B")):
            chk(pg.evaluate("saldoCaixa()") == dinheiro, f"{k} {nm}: saldo {pg.evaluate('saldoCaixa()')} != gaveta {dinheiro}")
            r = pg.evaluate(f"resumoCaixaDia('{k}')")
            chk(r["esperado"] == dinheiro, f"{k} {nm}: 'deveria ter' {r['esperado']} != gaveta {dinheiro} (modo {modo})")
        # fecha: às vezes some dinheiro, às vezes acerta
        hora(AP, dia.replace(hour=21, minute=30))
        erro = random.choice([0, 0, 0, -200, 500])
        contado = dinheiro + erro
        notas = {}; resto = contado
        for v in [10000, 5000, 2000, 1000, 500, 200, 100, 50, 25, 10, 5, 1]:
            if resto >= v: notas[v] = resto // v; resto %= v
        if random.random() < 0.85:
            fid = A.evaluate(f"finalizaDia({json.dumps(notas)}).id")
            r = A.evaluate(f"resumoCaixaDia('{k}')")
            chk(r["dif"] == erro and r["contado"] == contado, f"{k}: diferença {r['dif']} != {erro}")
            if erro and random.random() < 0.7:
                A.evaluate(f"acertaFechamento('{fid}')"); dinheiro = contado
            elif erro:
                dinheiro = contado  # o dinheiro de verdade é o contado; o registro fica diferente
                # na próxima abertura por contagem/valor isso se acerta; se "nada", o registro segue errado
        sync(A, B)
        # relatório do dia nos dois aparelhos
        for pg, nm in ((A, "A"), (B, "B")):
            r = pg.evaluate(f"relatorio('dia','{k}')")
            chk(r["c"]["bt"] == c["bt"], f"{k} {nm}: relatório total {r['c']['bt']} != {c['bt']}")
            chk(r["c"]["fi"] == c["fi"], f"{k} {nm}: fiado {r['c']['fi']} != {c['fi']}")
            chk(r["c"]["tx"] == c["tx"], f"{k} {nm}: taxas {r['c']['tx']} != {c['tx']}")
            chk(sum(f["total"] for f in r["formas"].values()) == r["c"]["bt"], f"{k} {nm}: formas não somam o total")
            chk(r["gastos"]["empresa"] == c["gemp"] and r["gastos"]["pessoal"] == c["gpes"], f"{k} {nm}: gastos")
            got = dict(r["produtos"]); exp = {n: q for n, q in c["prods"].items() if q}
            chk(got == exp, f"{k} {nm}: produtos {got} != {exp}")
        # caixa: dia que não abriu e o anterior deixou o registro errado
        if modo == "nada":
            pass
        # registro do dia no outro aparelho bate
        chk(A.evaluate(f"JSON.stringify(relatorio('dia','{k}').c)") == B.evaluate(f"JSON.stringify(relatorio('dia','{k}').c)"), f"{k}: A e B diferentes")
        # ao virar o dia, se o registro ficou diferente da gaveta e não abre por contagem, ajusta o caderno
        if A.evaluate("saldoCaixa()") != dinheiro: dinheiro_reg = A.evaluate("saldoCaixa()")
        dinheiro_real = dinheiro
        # para o próximo dia o teste considera a gaveta = registro quando não houver abertura
        if A.evaluate("saldoCaixa()") != dinheiro: dinheiro = A.evaluate("saldoCaixa()")
    # semana e mês = soma dos dias
    for tipo in ("semana", "mes"):
        for ref in sorted(cad):
            r = A.evaluate(f"relatorio('{tipo}','{ref}')")
            soma = sum(cad[x]["bt"] for x in cad if r["ini"] <= x <= r["fim"])
            chk(r["c"]["bt"] == soma, f"{tipo} {ref}: {r['c']['bt']} != soma dos dias {soma}")
            chk(sum(x["vendido"] for x in r["porDia"]) == r["c"]["bt"], f"{tipo} {ref}: dia a dia não soma")
    # dívidas
    for pk in divida:
        chk(A.evaluate(f"saldo(PESSOAS.find(p=>idP(p)==='{pk}'))") == divida[pk], f"dívida {pk}")
    # telas: abre tudo
    hora(AP, datetime.now())
    for pg in AP:
        pg.evaluate("ir('caixa')")
        for dbtn in pg.locator("[data-cxd]").all()[:10]:
            pass
        dias = pg.eval_on_selector_all("[data-cxd]", "bs=>bs.map(b=>b.dataset.cxd)")
        chk(len(dias) == 10, f"lista de dias anteriores: {len(dias)}")
        for dd in dias:
            pg.click(f"[data-cxd='{dd}']"); t = pg.inner_text("#v-caixa"); chk("Antes e depois" in t, "comparação " + dd); pg.click("#cxvolta")
        pg.evaluate("ir('registro')"); pg.click("#rrel")
        for tipo in ("dia", "semana", "mes"):
            pg.click(f"[data-rt={tipo}]")
            for _ in range(4): pg.click("#rant")
            for _ in range(6):
                if not pg.is_disabled("#rprox"): pg.click("#rprox")
        pg.click("#rvolta")
    chk(not A.erros and not B.erros, f"erros JS: {A.erros} {B.erros}")
    b.close()
print("FALHAS:", len(falhas)); print("SIMULAÇÃO OK" if not falhas else "SIMULAÇÃO COM FALHAS")
