# Servidor do M&M Delícias (login, dados compartilhados, caixa e lucro)

O que já existe nesta etapa:

- Login com senha única (guardada só como hash no banco, nunca em texto)
- "Manter login": 60 dias. Sem marcar, sai sozinho após 12 horas parado
- Botão "Mostrar" para ver a senha enquanto digita
- Lista de dispositivos conectados, com opção de desconectar qualquer um
- Troca de senha (desconecta os outros aparelhos)
- Bloqueio contra tentativas erradas (5 por IP ou 20 no total, em 10 minutos)
- O próprio servidor entrega o app (pasta `static/`)

**Importante:** nesta etapa os dados do restaurante (vendas, estoque, fiados...) ainda ficam
guardados em cada celular. A tela de login controla o acesso ao app, mas a proteção real dos
dados só vem na próxima etapa, quando eles passarem para o banco do servidor.

## 1. Rodar no seu computador

Precisa do Python 3.10 ou mais novo. Abra um terminal DENTRO da pasta `servidor`.

```bash
python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\activate
# Mac/Linux:             source .venv/bin/activate
pip install -r requirements.txt
```

Defina a senha e ligue (a senha NÃO fica em nenhum arquivo do projeto):

```bash
# Windows (PowerShell)
$env:SENHA_INICIAL="insira uma senha"
$env:AMBIENTE="dev"
python app.py

# Mac/Linux
SENHA_INICIAL='insira uma senha' AMBIENTE=dev python app.py
```

Deixe essa janela aberta e abra **http://localhost:5000** no navegador.
IMPORTANTE: não abra o arquivo `static/index.html` com duplo clique. O app precisa ser aberto
pelo endereço do servidor, senão aparece "Sem conexão com o servidor".

Testes automáticos: `python -m unittest -v`


## 1b. Abrir pelo celular (mesmo Wi-Fi)

Ligue o servidor assim (além das variáveis de antes):

```bash
# Windows (PowerShell)
$env:HOST="0.0.0.0"
python app.py
```

No celular, conectado ao MESMO Wi-Fi, abra `http://IP-DO-COMPUTADOR:5000`
(o IP aparece no `ipconfig`, em "Endereço IPv4", algo como 192.168.0.15).
Se o Windows perguntar sobre o firewall, permita o Python em redes privadas.
Use só em Wi-Fi de confiança: nessa forma a conexão não é criptografada (http).


## Dados compartilhados entre aparelhos (etapa 2)

Vendas, estoque (com subdivisões), gastos, contas, fiados, maquininhas e pedidos guardados
agora são sincronizados pelo servidor. Cada aparelho guarda uma cópia local e envia só o que mudou;
o servidor junta tudo. Duas vendas ao mesmo tempo em aparelhos diferentes somam no estoque.

- Se ficar sem internet, o app continua funcionando e envia tudo quando a conexão voltar.
- No canto da barra do topo aparece o estado: Sincronizado, Sincronizando, Sem conexão.
  Tocar nele força uma sincronização.
- Na primeira vez em cada aparelho, o app pergunta o que fazer com os dados que já estão nele
  (enviar ao servidor, usar os do servidor ou juntar). Faça um backup TXT antes.
- Mantenha o servidor com UM processo (`gunicorn app:app`, sem `--workers`). O aviso de
  "tem novidade" fica na memória do processo.
- Testes: `python -m unittest -v` (login e sincronização).


## Versões e novidades

A versão do app fica escrita em um lugar só: a primeira entrada do arquivo `changelog.json`.
O servidor lê esse arquivo ao iniciar, grava a versão dentro da página e a compara com a que está
rodando em cada aparelho. Quando são diferentes, o app mostra "Nova versão disponível" com o botão
**Atualizar agora**, e a tela **Novidades** lista o que mudou em cada versão.

Para lançar uma versão nova: acrescente uma entrada NO TOPO do `changelog.json`
(`versao`, `data`, `titulo` e `itens`), suba os arquivos alterados para o GitHub e espere o Render
ficar Live. Em cada atualização que eu entregar, o `changelog.json` já vai com a nova versão.


## Caixa, custos e lucro (versão 3.0.0)

- **Fiados** podem ser lançados direto na conta da pessoa, com data e hora (para passar o caderno).
  O lançamento vai para o Registro na data escolhida e não mexe no estoque.
- **Consumo pessoal** é uma forma de pagamento: desconta do estoque e não entra no total vendido.
- **Custo** por produto, **desperdício** no estoque e **lucro do dia** no Registro e no menu.
- **Caixa**: saldo, entradas e saídas, vendas em dinheiro (já com o troco descontado) e contagem de
  notas e moedas em reais.


## Testes (pasta `testes`)

Rodam contra um servidor em modo de teste no seu computador (nunca contra o Render: os testes criam e
apagam dados). Os de navegador precisam do Playwright (`pip install playwright` e `playwright install chromium`).
Os testes usam a senha falsa `senha-de-teste`, que não é a senha do app: ligue o servidor de teste com
`SENHA_INICIAL='senha-de-teste' AMBIENTE=dev`. A senha de verdade fica só no Render e, no banco, como hash.

- `python -m unittest -v`: servidor (login e sincronização)
- `node testes/sincronizacao.js http://localhost:5000`: sincronização entre aparelhos, sem internet, formato antigo
- `python testes/navegador.py http://localhost:5000`: fiado, pagamento, nome, custo por subdivisão
- `python testes/dois_aparelhos.py http://localhost:5000`: mesas, caixa, subdivisões e distribuição com dois aparelhos
- `python testes/sem_internet.py http://localhost:5000`: abrir sem internet e com o servidor dormindo
- `python testes/exploracao.py http://localhost:5000`: renomear/apagar pessoa, contas, backup, avisos, tutorial
- `python testes/fiados.py http://localhost:5000`: bateria de fiados, com um e com dois aparelhos
- `python testes/caixa_relatorios.py http://localhost:5000`: fiado pago no cartão, abrir e finalizar o dia no caixa, relatórios
- `python testes/relatorios_gastos_fiados.py http://localhost:5000`: relatórios de gastos e de fiados
- `python testes/gastos_data.py http://localhost:5000`: gastos com data e hora (lançar em outro dia, editar a data, dois aparelhos)
- `python testes/conflitos.py http://localhost:5000`: produtos cadastrados ao mesmo tempo nos dois aparelhos, conta paga nos dois, pagamento desfeito enquanto o outro edita, venda apagada enquanto o outro renomeia a pessoa
- `python testes/geral.py http://localhost:5000 [semente] [rodadas]`: simulação geral com dois aparelhos fazendo de tudo ao acaso, conferindo as regras a cada rodada
- `python testes/caixa_casos.py http://localhost:5000`: dois aparelhos abrindo o dia juntos, reabrir, venda depois de finalizar, fechar de madrugada
- `python testes/simulacao.py http://localhost:5000 [semente]`: 12 dias de uso com dois aparelhos, conferindo caixa e relatórios

## 2. Colocar na internet (Render + Neon + GitHub)

1. **GitHub:** crie um repositório e suba esta pasta. Confira que `.env` e `*.db` não foram junto
   (o `.gitignore` já impede).
2. **Neon (banco):** crie um projeto em neon.com e copie a *connection string*
   (começa com `postgresql://`).
3. **Render (servidor):** New > Web Service > conecte o repositório do GitHub.
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app`
   - Variáveis de ambiente: `DATABASE_URL` (a do Neon) e `SENHA_INICIAL` (a senha do sistema).
   - NÃO crie a variável `AMBIENTE` (ela só existe para uso local).
4. Quando terminar, o Render mostra o endereço (algo como `https://seu-app.onrender.com`).

## 3. Segurança, em resumo

- A senha inicial só é lida na primeira vez que o servidor sobe (vira hash no banco).
  Depois, troque pela tela **Dispositivos > Trocar senha**.
- Esqueceu a senha? No Render, crie `RESETAR_SENHA=sim` e coloque a nova em `SENHA_INICIAL`,
  faça o deploy e depois APAGUE a variável `RESETAR_SENHA`. Todos os aparelhos são desconectados.
- O cookie de login é `HttpOnly`, `SameSite=Lax` e `Secure` (só por HTTPS).
- Não coloque a senha no código, no GitHub, nem em mensagens.

## 4. Estrutura

```
app.py              servidor (rotas, login, banco)
test_login.py       testes automáticos
static/index.html   o app (tela de login, menu, tudo)
requirements.txt
```
