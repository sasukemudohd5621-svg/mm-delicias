"""Simulação geral: dois aparelhos fazendo de tudo ao acaso (vendas, mesas, fiados, gastos, estoque, caixa,
desperdício, apagar, renomear, ficar sem internet...) e, a cada rodada, conferindo regras que nunca podem quebrar.
Uso: python testes/geral.py http://localhost:5058 [semente] [rodadas]"""
import sys, json, random
from playwright.sync_api import sync_playwright
URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000").rstrip("/") + "/"
SEMENTE = int(sys.argv[2]) if len(sys.argv) > 2 else 1
RODADAS = int(sys.argv[3]) if len(sys.argv) > 3 else 8
random.seed(SEMENTE)
falhas = []
def chk(c, m):
    if not c: falhas.append(m); print("FALHA -", m)
def entrar(b, nome):
    ctx = b.new_context(viewport={"width": 390, "height": 844}); pg = ctx.new_page(); pg.erros = []; pg.ctx = ctx; pg.nome = nome
    pg.on("pageerror", lambda e: pg.erros.append(str(e) + " @ " + (e.stack or "").replace("\n", " ")[:300]))
    pg.goto(URL); pg.fill("#lsenha", "senha-de-teste"); pg.fill("#lnome", nome); pg.check("#lmanter")
    pg.click("#lentrar"); pg.wait_for_timeout(1500)
    if pg.is_visible("#modalSync"): pg.locator("#sbtns button").first.click(); pg.wait_for_timeout(800)
    pg.evaluate("pulsar=async()=>{}"); pg.offline = False
    return pg
def sync(*pgs):
    for _ in range(2):
        for pg in pgs:
            if pg.offline: continue
            pg.evaluate("sincronizar().catch(()=>{})"); pg.wait_for_function("!sync.rodando", timeout=15000)

# regras conferidas dentro do aparelho
REGRAS = r"""(()=>{const e=[],h=lerHist();
  // 1. cada compra fiada tem a linha no Registro, e cada linha "Fiado" tem a compra
  PESSOAS.forEach(p=>{p.compras.forEach(c=>{if(!h.some(x=>ehFiado(x)&&x.ts===c.ts))e.push('compra sem Registro: '+p.nome+' '+c.desc)});
    p.pagos.forEach(c=>{if(!h.some(x=>x.recebidoFiado&&x.ref===idP(p)+':'+c.ts))e.push('pagamento sem Registro: '+p.nome)})});
  h.forEach(x=>{if(ehFiado(x)&&!PESSOAS.some(p=>p.compras.some(c=>c.ts===x.ts)))e.push('Fiado no Registro sem conta: '+x.desc);
    if(x.recebidoFiado&&!PESSOAS.some(p=>p.pagos.some(c=>idP(p)+':'+c.ts===x.ref)))e.push('Recebido sem pagamento: '+x.desc)});
  // 2. dinheiro do caixa bate com o Registro
  CAIXA.forEach(m=>{if(m.tipo==='venda'&&m.ref&&!h.some(x=>String(x.ts)===m.ref&&x.metodo==='Dinheiro'&&x.total===m.valor))e.push('caixa com venda que não existe: '+m.motivo);
    if(m.tipo==='fiado'&&!h.some(x=>x.recebidoFiado&&x.ref===m.ref&&x.metodo==='Dinheiro'))e.push('caixa com pagamento que não existe')});
  h.forEach(x=>{if(x.metodo==='Dinheiro'&&!x.recebidoFiado&&!CAIXA.some(m=>m.tipo==='venda'&&m.ref===String(x.ts)))e.push('venda em dinheiro fora do caixa: '+x.desc)});
  // 3. estoque e pendências nunca negativos; ids únicos
  PRODUTOS.forEach(p=>{if(p[2]<0||pend(p)<0||subs(p).some(s=>s.qtd<0))e.push('estoque negativo: '+p[0])});
  if(new Set(PRODUTOS.map(p=>norm(p[0]))).size!==PRODUTOS.length)e.push('produto repetido');
  if(new Set(PESSOAS.map(idP)).size!==PESSOAS.length)e.push('pessoa repetida');
  if(new Set(mesas.map(idMesa)).size!==mesas.length)e.push('mesa repetida');
  if(new Set(h.map(x=>x.ts)).size!==h.length)e.push('duas vendas com o mesmo instante');
  // 4. a venda de cada produto: o texto bate com os itens gravados (índice do produto certo)
  h.forEach(x=>{if(!x.it||x.recebidoFiado)return;const nomes=String(x.desc).split(', ').map(t=>/^(\d+) (.+)$/.exec(t)).filter(m=>m&&!/R\$/.test(m[2])).map(m=>m[2]+'='+m[1]).sort().join();
    const pelos=Object.entries(deNomes(x.itn,x.it)).map(([i,q])=>(PRODUTOS[i]?PRODUTOS[i][0]:'?')+'='+q).sort().join();if(nomes!==pelos)e.push('itens da venda apontam outro produto: '+x.desc+' -> '+pelos)});
  // 4a. gasto: o dia bate com a data e hora escolhidas
  GASTOS.forEach(g=>{if(g.dia!==chaveDia(new Date(quandoG(g))))e.push('gasto com dia errado: '+g.local)});
  if(new Set(GASTOS.map(g=>g.ts)).size!==GASTOS.length)e.push('gasto repetido');
  // 4b. contas pagas: cada pagamento tem o gasto e vice-versa; nenhuma conta paga duas vezes
  PAGAS.forEach(x=>{if(!GASTOS.some(g=>g.pid===x.pid))e.push('conta paga sem gasto: '+x.nome)});
  GASTOS.forEach(g=>{if(g.pid&&!PAGAS.some(x=>x.pid===g.pid)&&!/paga também/.test(g.local))e.push('gasto de conta sem pagamento: '+g.local)});
  if(new Set(PAGAS.map(x=>x.cid+'|'+x.mes)).size!==PAGAS.length)e.push('conta paga duas vezes');
  // 5. relatórios somam certo
  const k=chaveDia(new Date()),r=relatorio('mes',k);
  if(r.porDia.reduce((a,d)=>a+d.vendido,0)!==r.c.bt)e.push('relatório do mês: dia a dia não soma');
  const g=relatorioGastos('mes',k),gm=GASTOS.filter(x=>x.dia>=g.ini&&x.dia<=g.fim).reduce((a,x)=>a+x.valor,0);if(g.total!==gm)e.push('relatório de gastos');
  if(g.empresa+g.pessoal+g.outros!==g.total)e.push('gastos por tipo não somam');
  const f=relatorioFiados('mes',k),ab=PESSOAS.reduce((a,p)=>a+Math.max(0,saldo(p)),0);if(f.aberto!==ab)e.push('fiado em aberto');
  if(Object.values(f.formas).reduce((a,x)=>a+x.total,0)!==f.recebido)e.push('fiado: formas não somam');
  if(resumoCaixaDia(k).esperado!==saldoCaixa()&&!resumoCaixaDia(k).fech)e.push('caixa: deveria ter != saldo');
  return e})()"""
ESTADO = "JSON.stringify(Object.fromEntries(Object.entries(leitura()).map(([c,o])=>[c,Object.keys(o).sort().map(k=>k+'#'+hObj(o[k]))])))"

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    A = entrar(b, "Dono"); B = entrar(b, "Funcionaria"); AP = [A, B]
    A.evaluate("""PRODUTOS=[['Fritos',500,200,1,[],0,0,200],['Assados',700,200,1,[],0,1,300],['Agua',300,200,1,[],0,2,100],['Lata',700,24,1,[{nome:'Coca',qtd:12},{nome:'Pepsi',qtd:12}],0,3,350]];guardar('mm_prod',PRODUTOS);
      PESSOAS=[{id:'celio',nome:'Celio',compras:[],pagos:[]},{id:'ana',nome:'Ana',compras:[],pagos:[]}];guardar('mm_pessoas',PESSOAS);
      salvarHist([]);GASTOS=[];guardar('mm_gastos',GASTOS);CAIXA=[];guardar('mm_caixa',CAIXA);CONTAGENS=[];guardar('mm_contagens',CONTAGENS);DESP=[];guardar('mm_desp',DESP);mesas=[];guardar('mm_mesas',mesas);
      MAQ={ativa:0,lista:[{nome:'Ton',conta:'',deb:1.5,cred:3.2,extra:0}]};guardar('mm_maq',MAQ);abreCaixa(10000,'')""")
    sync(A, B)
    n_prod = [0]
    def acao(pg):
        J = pg.evaluate
        a = random.choice(["venda"] * 6 + ["mesa", "abre_mesa", "fiado", "edita_fiado", "paga", "apaga", "gasto", "edita_gasto", "apaga_gasto",
                           "desp", "remove_desp", "conta", "conta", "desfaz_conta", "estoque", "produto", "pessoa", "renomeia", "caixa", "distribui", "offline", "online", "telas"])
        nprod = J("PRODUTOS.length")
        if a == "venda" or a == "mesa":
            cart = {str(i): random.randint(1, 3) for i in random.sample(range(nprod), random.randint(1, min(2, nprod)))}
            ex = "[{desc:'Entrega',valor:200}]" if random.random() < 0.2 else "[]"
            if a == "mesa":
                J(f"cart={json.dumps(cart)};extras={ex};guardarPedido()"); return a
            met = random.choice(["Dinheiro", "Dinheiro", "Pix", "Cartão Débito", "Cartão Crédito", "Fiado", "Consumo pessoal"])
            pk = J("PESSOAS.length?idP(PESSOAS[Math.floor(Math.random()*PESSOAS.length)]):null")
            if met == "Fiado" and not pk: met = "Pix"
            J(f"cart={json.dumps(cart)};extras={ex};metodo={json.dumps(met)};recebido='999,00';pessoaK={json.dumps(pk)};finalizar();fim=null")
        elif a == "abre_mesa":
            mid = J("mesas.length?idMesa(mesas[0]):null")
            if mid:
                J(f"abrirMesa({json.dumps(mid)})"); pg.wait_for_function("!abrindoMesa", timeout=15000)
                J("if(Object.keys(cart).length||extras.length){metodo='Pix';finalizar();fim=null}")
        elif a == "fiado":
            J("PESSOAS.length&&criaFiado(PESSOAS[Math.floor(Math.random()*PESSOAS.length)],'caderno',Math.floor(Math.random()*3000)+100,chaveDia(new Date()),'')")
        elif a == "edita_fiado":
            J("(()=>{const p=PESSOAS.find(q=>q.compras.length);if(p)editaFiado(p,0,'editado',1234,chaveDia(new Date(p.compras[0].ts)),'')})()")
        elif a == "paga":
            f = random.choice(["Dinheiro", "Pix", "Cartão Débito", "Cartão Crédito", "Outro"])
            J(f"(()=>{{const p=PESSOAS.find(q=>saldo(q)>0);if(p)criaPagamento(p,Math.max(1,Math.floor(saldo(p)/2)),'{f}')}})()")
        elif a == "apaga":
            J("(()=>{const n=lerHist().length;if(n)apagarVenda(Math.floor(Math.random()*n))})()")
        elif a == "gasto":
            J("novoGasto(Math.floor(Math.random()*5000)+100,['Mercado','mercado','Gás','Luz'][Math.floor(Math.random()*4)],['empresa','pessoal',undefined][Math.floor(Math.random()*3)],Math.random()<0.5?Date.now():Date.now()-Math.floor(Math.random()*20*864e5))")
        elif a == "edita_gasto":
            J("if(GASTOS.length){const g=GASTOS[Math.floor(Math.random()*GASTOS.length)];editaGasto(g,777,g.local,g.tipo,Math.random()<0.5?undefined:Date.now()-Math.floor(Math.random()*20*864e5))}")  # como o Editar
        elif a == "apaga_gasto":
            J("if(GASTOS.length){const rm=GASTOS.splice(Math.floor(Math.random()*GASTOS.length),1)[0];if(rm.pid){PAGAS=PAGAS.filter(x=>x.pid!==rm.pid);guardar('mm_pagas',PAGAS)}guardar('mm_gastos',GASTOS)}")  # como o botão Remover
        elif a == "conta" and not pg.offline:  # pela tela, como a dona faz
            J("ir('gastos');gTela='contas';renderGastos()")
            if not J("CONTAS.length"):
                pg.fill("#cn", "Pão"); pg.select_option("#cf", "diaria"); pg.click("#ca"); pg.wait_for_timeout(100)
            if pg.locator("[data-sim]").count():
                pg.locator("[data-sim]").first.click(); pg.fill("#cv", "15,00"); pg.locator("[data-ok]").first.click()
                pg.wait_for_timeout(100)
                if pg.is_visible("#tEmp"): pg.click("#tEmp")
                pg.wait_for_timeout(600)
            J("ir('catalogo')")
        elif a == "desfaz_conta":
            J("if(PAGAS.length){const x=PAGAS[0];PAGAS=PAGAS.filter(y=>y!==x);GASTOS=GASTOS.filter(g=>g.pid!==x.pid);guardar('mm_pagas',PAGAS);guardar('mm_gastos',GASTOS)}")
        elif a == "desp":
            J("(()=>{const i=Math.floor(Math.random()*PRODUTOS.length),p=PRODUTOS[i];registraDesperdicio(i,1,subs(p).length?subs(p)[0].nome:'','caiu')})()")
        elif a == "remove_desp":
            J("DESP.length&&removeDesperdicio(DESP[0].id)")
        elif a == "estoque":
            J("(()=>{const p=PRODUTOS[Math.floor(Math.random()*PRODUTOS.length)];if(!subs(p).length){p[2]+=10;salvaP()}})()")
        elif a == "produto":
            n_prod[0] += 1; nome = f"Novo{pg.nome[0]}{n_prod[0]}"
            J(f"PRODUTOS.push(['{nome}',400,50,1,[],0,undefined,150]);salvaP()")
        elif a == "pessoa":
            nome = random.choice(["Bia", "Zé", "Carlos", "Duda"]) + pg.nome[0]
            J(f"if(!PESSOAS.some(q=>norm(q.nome)===norm('{nome}'))){{PESSOAS.push({{id:novoIdP('{nome}'),nome:'{nome}',compras:[],pagos:[]}});guardar('mm_pessoas',PESSOAS)}}")
        elif a == "renomeia":
            J("(()=>{const p=PESSOAS[Math.floor(Math.random()*PESSOAS.length)];if(p)renomeiaPessoa(p,p.nome.replace(/ \\d+$/,'')+' '+Math.floor(Math.random()*99))})()")
        elif a == "caixa":
            J(random.choice(["movCaixa('adicionar',1000,'troco')", "movCaixa('retirar',-500,'gás')"]))
        elif a == "distribui":
            J("(()=>{const i=PRODUTOS.findIndex(p=>subs(p).length&&pend(p)>0);if(i>=0){const k=subs(PRODUTOS[i]).findIndex(s=>s.qtd>0);if(k>=0)distribuir(i+':'+k)}})()")
            pg.wait_for_function("!distribuindo", timeout=15000)
        elif a == "offline" and not pg.offline:
            pg.ctx.set_offline(True); pg.offline = True
        elif a == "online" and pg.offline:
            pg.ctx.set_offline(False); pg.offline = False
        elif a == "telas":
            for t in ["catalogo", "estoque", "registro", "gastos", "fiados", "maq", "backup", "caixa", "novidades", "tutorial"]:
                J(f"ir('{t}')")
            J("ir('registro');relat={kind:'vendas',tipo:'semana',ref:chaveDia(new Date())};renderRegistro();ir('gastos');relat={kind:'gastos',tipo:'mes',ref:chaveDia(new Date())};renderGastos();ir('fiados');relat={kind:'fiados',tipo:'dia',ref:chaveDia(new Date())};renderFiados();ir('catalogo')")
        return a

    contagem = {}; LOG = []
    for rodada in range(RODADAS):
        for _ in range(random.randint(15, 30)):
            pg = random.choice(AP); a = acao(pg); contagem[a] = contagem.get(a, 0) + 1
            if a in ("paga", "apaga", "renomeia", "edita_fiado", "fiado", "pessoa", "offline", "online"): LOG.append(f"{pg.nome}:{a}{' (off)' if pg.offline else ''} pagos={pg.evaluate('JSON.stringify(PESSOAS.map(p=>[p.nome,p.pagos.map(x=>x.ts%100000)]))')} rec={pg.evaluate('JSON.stringify(lerHist().filter(x=>x.recebidoFiado).map(x=>[x.pessoa,x.ref.slice(-5)]))')}")
            if a in ("conta", "desfaz_conta", "apaga_gasto", "edita_gasto") or a in ("offline", "online"): LOG.append(f"{pg.nome}:{a}{' (off)' if pg.offline else ''} pagas={pg.evaluate('JSON.stringify(PAGAS.map(x=>x.pid+x.mes))')} gpid={pg.evaluate('JSON.stringify(GASTOS.filter(g=>g.pid).map(g=>g.pid))')}")
            if random.random() < 0.3: LOG.append(f"sync {pg.nome}")
            if LOG and LOG[-1] == f"sync {pg.nome}": sync(pg)
        # todo mundo online e sincroniza
        for pg in AP:
            if pg.offline: pg.ctx.set_offline(False); pg.offline = False
        sync(A, B); sync(A, B)
        for pg in AP:
            for e in pg.evaluate(REGRAS):
                chk(False, f"rodada {rodada} {pg.nome}: {e}")
                if not getattr(pg, "mostrou", False): pg.mostrou = True; print("\n".join(LOG[-40:]))
        ea, eb = A.evaluate(ESTADO), B.evaluate(ESTADO)
        if ea != eb:
            da, db = json.loads(ea), json.loads(eb)
            for c in da:
                if da[c] != db[c]:
                    sa, sb = set(da[c]), set(db[c])
                    chk(False, f"rodada {rodada}: '{c}' diferente nos aparelhos: só A {sorted(sa-sb)[:3]} só B {sorted(sb-sa)[:3]}")
        # backup: recuperar o próprio backup não traz nada; o texto sai sem erro
        n = A.evaluate("(()=>{const cur=leitura(),bk=leituraDe(JSON.parse(JSON.stringify(dadosBackup())));let n=0;COLS.forEach(c=>{for(const id in bk[c])if(!(id in cur[c]))n++});return n})()")
        chk(n == 0, f"rodada {rodada}: backup traria {n} registros que não existem")
        A.evaluate("textoBackup().length")
        print(f"rodada {rodada}: {A.evaluate('lerHist().length')} vendas, {A.evaluate('PESSOAS.length')} pessoas, {A.evaluate('mesas.length')} mesas, caixa {A.evaluate('saldoCaixa()')}")
    for pg in AP:
        chk(not pg.erros, f"{pg.nome}: erros de JavaScript {pg.erros[:3]}")
    print("ações:", dict(sorted(contagem.items())))
    b.close()
print("FALHAS:", len(falhas)); print("SIMULAÇÃO GERAL OK" if not falhas else "SIMULAÇÃO GERAL COM FALHAS")
