# Servidor do M&M Delícias (etapa 1: login)

O que já existe nesta etapa:

- Login com senha única (guardada só como hash no banco, nunca em texto)
- "Manter login": 60 dias. Sem marcar, sai sozinho após 12 horas parado
- Lista de dispositivos conectados, com opção de desconectar qualquer um
- Troca de senha (desconecta os outros aparelhos)
- Bloqueio contra tentativas erradas (5 por IP ou 20 no total, em 10 minutos)
- O próprio servidor entrega o app (pasta `static/`)

**Importante:** nesta etapa os dados do restaurante (vendas, estoque, fiados...) ainda ficam
guardados em cada celular. A tela de login controla o acesso ao app, mas a proteção real dos
dados só vem na próxima etapa, quando eles passarem para o banco do servidor.

## 1. Rodar no seu computador

Precisa do Python 3.10 ou mais novo.

```bash
cd servidor
python -m venv .venv
# Windows:   .venv\Scripts\activate
# Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Defina a senha e rode (a senha NÃO fica em nenhum arquivo do projeto):

```bash
# Mac/Linux
SENHA_INICIAL='*********' AMBIENTE=dev python app.py

# Windows (PowerShell)
$env:SENHA_INICIAL="*********"; $env:AMBIENTE="dev"; python app.py
```

Abra http://localhost:5000 no navegador. Usa um banco SQLite (arquivo `dados.db`).

Testes automáticos: `python -m unittest -v` (rodam com uma senha de teste, sem mexer no seu banco).

## 2. Colocar na internet (Render + Neon + GitHub)

1. **GitHub:** crie um repositório e suba esta pasta. Confira que `.env` e `*.db` não foram junto
   (o `.gitignore` já impede).
2. **Neon (banco):** crie um projeto em neon.com, copie a *connection string*
   (começa com `postgresql://`).
3. **Render (servidor):** New > Web Service > conecte o repositório do GitHub.
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app`
   - Environment (variáveis):
     - `DATABASE_URL` = a connection string do Neon
     - `SENHA_INICIAL` = a senha do sistema
     - NÃO crie a variável `AMBIENTE` (ela só existe para uso local)
4. Quando terminar o deploy, o Render mostra o endereço (algo como `https://seu-app.onrender.com`).
   Abra no celular e entre com a senha.

## 3. Segurança, em resumo

- A senha inicial só é lida na primeira vez que o servidor sobe (ela vira hash no banco).
  Depois disso, troque pela tela **Dispositivos > Trocar senha**.
- Esqueceu a senha? No Render, crie `RESETAR_SENHA=sim` e coloque a nova em `SENHA_INICIAL`,
  faça o deploy e depois APAGUE a variável `RESETAR_SENHA`. Todos os aparelhos são desconectados.
- O cookie de login é `HttpOnly`, `SameSite=Lax` e `Secure` (só por HTTPS).
- Não coloque a senha no código, no GitHub, nem em mensagens.

## 4. Estrutura

```
app.py          servidor (rotas, login, banco)
test_login.py   testes automáticos
static/index.html   o app (tela de login, menu, tudo)
requirements.txt
```

## 5. Próximas etapas

Mover para o banco do servidor: produtos/estoque, vendas, gastos, contas, fiados e maquininhas,
todos exigindo login. Depois, importar o backup TXT que o app já gera.
