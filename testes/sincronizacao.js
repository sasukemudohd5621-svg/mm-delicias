// Teste da sincronização: aparelhos simulados (código real do app) conversando com o servidor real.
// Uso: node testes/sincronizacao.js http://localhost:5058   (servidor em modo de teste, senha senha-de-teste)
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const BASE=process.argv[2]||"http://localhost:5000";
const html=fs.readFileSync(path.join(__dirname,'..','static','index.html'),'utf8');
const parte=(a,b)=>html.split(a)[1].split(b)[0];
const logica=parte('/* ==LOGICA-INICIO== */','/* ==LOGICA-FIM== */');
const eng=parte('/* ==SYNC-INICIO== */','/* ==SYNC-FIM== */');
const linha=re=>{const m=html.match(re);if(!m)throw new Error("não achei "+re);return m[0]};
const helpers=[/const p2=[^\n]+/,/function chaveDia\([^\n]+/,/const fmt=[^\n]+/,/const norm=t=>[^\n]+/,/const subs=p=>[^\n]+/,/const somaSubs=[^\n]+/,/const idMesa=[^\n]+/,/const idP=[^\n]+/,/const novoIdP=nome=>\{[\s\S]*?\n\};/,/const idxPessoa=[^\n]+/,/function proxNome\(\)[^\n]+/,/function novaMesa\(\)\{[\s\S]*?\n\}/].map(linha).join("\n");
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let nIP=0;
async function login(){
  const r=await fetch(BASE+"/api/login",{method:"POST",headers:{"Content-Type":"application/json","X-Forwarded-For":"10.9.0."+(++nIP)},body:JSON.stringify({senha:"senha-de-teste",manter:true,nome:"t"})});
  assert.equal(r.status,200);return r.headers.get("set-cookie").split(";")[0];
}
async function aparelho(produtos,mem,cookie){ // mem: o "localStorage" (passar o mesmo = reabrir o app no mesmo celular)
  mem=mem||{};const COOKIE=cookie||await login();
  const st={offline:false};
  const ctx=vm.createContext({console,setTimeout:()=>0,clearTimeout(){},fetch,BASE,COOKIE,JSON,Object,Math,Promise,String,Number,Array,Set,Date,st,
    localStorage:{getItem:k=>k in mem?mem[k]:null,setItem:(k,v)=>{mem[k]=String(v)},removeItem:k=>{delete mem[k]}},document:{hidden:false,activeElement:null}});
  vm.runInContext(`${helpers}
function carregar(k,d){const v=localStorage.getItem(k);return v?JSON.parse(v):d}
function guardar(k,v){localStorage.setItem(k,JSON.stringify(v))}
function lerHist(){return carregar("mm_vendas",[])}
function salvarHist(h){localStorage.setItem("mm_vendas",JSON.stringify(h))}
function avisoEspaco(){}
let PRODUTOS=carregar("mm_prod",${JSON.stringify(produtos)});
let PESSOAS=carregar("mm_pessoas",[]),GASTOS=carregar("mm_gastos",[]),CONTAS=carregar("mm_contas",[]),PAGAS=carregar("mm_pagas",[]),MAQ=carregar("mm_maq",{ativa:0,lista:[{nome:"M1",conta:"",deb:1,cred:2}]}),mesas=carregar("mm_mesas",[]),cart={},extras=[];
function dadosBackup(){return {x:1}}
const $=()=>new Proxy({},{get:(t,k)=>t[k],set:(t,k,v)=>{t[k]=v;return true}});
let ESTADO="",ESCOLHAS=[];
function mostraSinc(e){ESTADO=e}
function refrescaTela(){}
function escolha(t,x,bt){bt[ESCOLHAS.shift()].f()}
async function api(url,opts={}){if(st.offline)throw new Error("sem internet");const r=await fetch(BASE+url,{method:opts.method||"GET",headers:{"Content-Type":"application/json",cookie:COOKIE},body:opts.body?JSON.stringify(opts.body):undefined});let d=null;try{d=await r.json()}catch(e){}return {ok:r.ok,status:r.status,d}}
${logica}
${eng}
carregaMeta();`,ctx);
  const run=c=>vm.runInContext(c,ctx);
  const esperar=async()=>{for(let i=0;i<300&&run("sync.rodando");i++)await sleep(10)};
  return {run,mem,COOKIE,st,esperar,
    async sync(){await run("sincronizar()");await esperar()},
    async iniciar(e){run(`ESCOLHAS=${JSON.stringify(e||[])}`);await run("iniciarSync()");await esperar()}};
}
const ok=m=>console.log("OK -",m);
const tamanho=mem=>Object.entries(mem).reduce((a,[k,v])=>a+k.length+v.length,0);
(async()=>{
  const prod=[["Fritos",500,40,1,[],0,0,200],["Lata",700,20,1,[{nome:"Coca",qtd:10,custo:400},{nome:"Pepsi",qtd:10}],0,1,300]];
  const A=await aparelho(prod); await A.iniciar([0]);
  assert.equal(A.run("ESTADO"),"ok");
  const meta=JSON.parse(A.mem.mm_sync);assert.equal(meta.v,2);assert.ok(meta.bh&&!meta.base);
  ok("1º aparelho envia os dados e guarda a cópia no formato novo (só impressões digitais)");
  const B=await aparelho([]); await B.iniciar([0]);
  assert.equal(B.run("PRODUTOS.length"),2);
  assert.equal(B.run("PRODUTOS[1][4][0].custo"),400);assert.equal(B.run("PRODUTOS[1][4][1].custo"),undefined);
  ok("2º aparelho recebe os produtos e o custo da subdivisão (Coca 4,00), sem mudança no servidor");

  // vendas ao mesmo tempo somam
  A.run("PRODUTOS[0][2]-=1;guardar('mm_prod',PRODUTOS)");B.run("PRODUTOS[0][2]-=2;guardar('mm_prod',PRODUTOS)");
  await A.sync();await B.sync();await A.sync();
  assert.equal(A.run("PRODUTOS[0][2]"),37);assert.equal(B.run("PRODUTOS[0][2]"),37);
  ok("vendas ao mesmo tempo nos dois aparelhos: 40 - 1 - 2 = 37 nos dois");

  // sem internet: muda o preço, FECHA o app, reabre e só então volta a internet; ao mesmo tempo o outro vende
  A.st.offline=true;
  A.run("PRODUTOS[0][1]=600;guardar('mm_prod',PRODUTOS)");
  await A.sync();assert.equal(A.run("ESTADO"),"erro");
  A.run("persisteBase()");                                   // o que o app faz ao ir para segundo plano
  B.run("PRODUTOS[0][2]-=5;guardar('mm_prod',PRODUTOS)");await B.sync();
  const A2=await aparelho([],A.mem,A.COOKIE);                 // reabriu o app no mesmo celular
  assert.equal(A2.run("PRODUTOS[0][1]"),600);
  await A2.iniciar([]);
  await B.sync();
  assert.equal(B.run("PRODUTOS[0][1]"),600);assert.equal(A2.run("PRODUTOS[0][2]"),32);assert.equal(B.run("PRODUTOS[0][2]"),32);
  ok("preço mudado sem internet, app fechado e reaberto: o preço chega ao servidor e a venda do outro aparelho não se perde (estoque 32)");

  // formato antigo da cópia (versão 3.0.0): converte sem perder alterações ainda não enviadas
  const velho=await aparelho([]);await velho.iniciar([0]);
  const baseAntiga=velho.run("leitura()");
  velho.mem.mm_sync=JSON.stringify({desde:0,base:baseAntiga});
  velho.run("GASTOS.push({ts:777,dia:'2026-11-01',valor:999,local:'Gás',tipo:'empresa'});guardar('mm_gastos',GASTOS)");
  const conv=await aparelho([],velho.mem,velho.COOKIE);
  assert.equal(JSON.parse(conv.mem.mm_sync).v,2);
  await conv.iniciar([]);await A2.sync();
  assert.ok(A2.run("GASTOS.some(g=>g.local==='Gás')"));
  ok("aparelho com a cópia no formato antigo é convertido e o gasto ainda não enviado chega aos outros");

  // editar algo que já existe DEPOIS de receber novidades do outro aparelho (bug achado na exploração)
  B.run("PRODUTOS[0][2]-=1;guardar('mm_prod',PRODUTOS)");await B.sync();await A2.sync();
  assert.equal(A2.run("sync.ult.maq.u===MAQ"),false);
  A2.run("MAQ.ativa=1;guardar('mm_maq',MAQ);const g=GASTOS.find(x=>x.local==='Gás');g.valor=1234;guardar('mm_gastos',GASTOS)");
  assert.ok(A2.run("mudancas(leitura()).every(m=>m.base)"));
  await A2.sync();await B.sync();await A2.sync();
  assert.equal(B.run("MAQ.ativa"),1);assert.equal(B.run("GASTOS.find(x=>x.local==='Gás').valor"),1234);
  assert.equal(A2.run("MAQ.ativa"),1);assert.equal(A2.run("GASTOS.find(x=>x.local==='Gás').valor"),1234);
  ok("trocar a maquininha e editar um gasto depois de receber novidades: a mudança fica e chega ao outro aparelho");

  // mudança feita DURANTE a sincronização (enquanto espera o servidor) + novidade do outro aparelho na mesma volta
  B.run("PRODUTOS[0][1]=650;guardar('mm_prod',PRODUTOS)");await B.sync();
  A2.run("GASTOS.push({ts:888,dia:'2026-11-02',valor:300,local:'Pão',tipo:'empresa'});guardar('mm_gastos',GASTOS)");
  const pr=A2.run("sincronizar()");                                  // começa a enviar o gasto...
  A2.run("{const g2=GASTOS.find(x=>x.local==='Gás');g2.valor=4321;guardar('mm_gastos',GASTOS)}"); // ...e edita outro gasto antes da resposta
  await pr;await A2.esperar();
  assert.equal(A2.run("PRODUTOS[0][1]"),650);                        // a novidade do outro aparelho chegou e não foi desfeita
  assert.equal(A2.run("GASTOS.find(x=>x.local==='Gás').valor"),4321); // a edição feita no meio não se perdeu
  await A2.sync();await B.sync();
  assert.equal(B.run("GASTOS.find(x=>x.local==='Gás').valor"),4321);assert.ok(B.run("GASTOS.some(x=>x.local==='Pão')"));
  assert.equal(A2.run("PRODUTOS[0][1]"),650);
  ok("edição feita no meio de uma sincronização não se perde, e a novidade do outro aparelho não é desfeita");

  // nada mudou: nada é reenviado (o servidor devolve os campos em outra ordem; isso não pode contar como mudança)
  await A2.sync();await B.sync();await A2.sync();await B.sync();
  assert.equal(A2.run("mudancas(leitura()).length"),0);assert.equal(B.run("mudancas(leitura()).length"),0);
  ok("depois de sincronizar, nenhum registro é reenviado à toa");
  // o que um aparelho apaga não volta quando o outro sincroniza
  A2.run("PESSOAS.push({id:novoIdP('Lia'),nome:'Lia',compras:[],pagos:[]});guardar('mm_pessoas',PESSOAS)");
  A2.run("criaFiado(PESSOAS.find(p=>p.nome==='Lia'),'para apagar',900,'2026-10-01','10:00');criaPagamento(PESSOAS.find(p=>p.nome==='Lia'),100,'Pix','2026-10-02')");
  await A2.sync();await B.sync();await A2.sync();
  A2.run("{const p=PESSOAS.find(q=>q.nome==='Lia');const c=p.compras[0];p.compras=[];p.pagos=[];salvarHist(lerHist().filter(x=>!(x.pid===idP(p))));guardar('mm_pessoas',PESSOAS)}");
  await A2.sync();await B.sync();await A2.sync();await B.sync();
  assert.equal(A2.run("PESSOAS.find(q=>q.nome==='Lia').compras.length+PESSOAS.find(q=>q.nome==='Lia').pagos.length"),0);
  assert.equal(B.run("PESSOAS.find(q=>q.nome==='Lia').compras.length+PESSOAS.find(q=>q.nome==='Lia').pagos.length"),0);
  ok("lançamento e pagamento removidos num aparelho não voltam quando o outro sincroniza");

  // mesas: os dois guardam pedido sem ter sincronizado -> as duas continuam existindo
  A2.run("cart={0:1};extras=[];mesas.push(novaMesa());cart={};guardar('mm_mesas',mesas)");
  B.run("cart={1:2};extras=[];mesas.push(novaMesa());cart={};guardar('mm_mesas',mesas)");
  assert.equal(A2.run("mesas[0].nome"),"Mesa 1");assert.equal(B.run("mesas[0].nome"),"Mesa 1");
  await A2.sync();await B.sync();await A2.sync();
  assert.equal(A2.run("mesas.length"),2);assert.equal(B.run("mesas.length"),2);
  ok("dois aparelhos guardando 'Mesa 1' ao mesmo tempo: as duas mesas continuam existindo");

  // espaço: 12 meses de vendas
  const L=await aparelho([]);await L.iniciar([0]);
  L.run(`(()=>{const h=lerHist();let t=Date.now()-360*86400000;for(let i=0;i<10800;i++){t+=2880000;const d=new Date(t);h.push({ts:t,dia:chaveDia(d),linha:p2(d.getDate())+"/"+p2(d.getMonth()+1)+" - 10:00 | 2 Fritos, 1 Lata | R$ 17,00 | Pix",desc:"2 Fritos, 1 Lata",total:1700,metodo:"Pix",it:{0:2,1:1},custo:750})}salvarHist(h)})()`);
  await L.sync();
  const dadosV=L.mem.mm_vendas.length,copia=L.mem.mm_sync.length;
  const antigo=JSON.stringify({desde:0,base:L.run("leitura()")}).length;
  console.log(`   12 meses: vendas ${(dadosV/1e6).toFixed(2)} mi; cópia antiga seria ${(antigo/1e6).toFixed(2)} mi, cópia nova ${(copia/1e6).toFixed(2)} mi`);
  assert.ok(copia<antigo/3);
  ok(`a cópia da sincronização ficou ${Math.round(antigo/copia)}x menor`);
  console.log("\nTESTE DE SINCRONIZAÇÃO PASSOU");
})().catch(e=>{console.error("FALHOU:",e.stack.split("\n").slice(0,5).join("\n"));process.exit(1)});
