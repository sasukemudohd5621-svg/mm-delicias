"""
Servidor do M&M Delícias (Flask).

Etapa 1: login com senha, "manter login" e lista de dispositivos conectados.
As próximas etapas vão mover produtos, vendas, fiados etc. para este servidor.

Como funciona o login:
- Existe uma única senha, guardada como hash (nunca em texto) no banco.
- Ao entrar, o servidor cria uma "sessão" (uma linha na tabela `sessoes`) e entrega
  ao aparelho um cookie com um código secreto aleatório. No banco guardamos só o
  hash desse código.
- "Manter login": a sessão dura 60 dias. Sem marcar, o cookie some ao fechar o
  navegador e a sessão expira após 12 horas sem uso.
- Cada sessão é um dispositivo: dá para listar e desconectar qualquer um.
"""
import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from functools import wraps

from flask import Flask, g, jsonify, request, send_from_directory

URL_BANCO = os.getenv("DATABASE_URL", "sqlite:///dados.db")
USA_PG = URL_BANCO.startswith(("postgres://", "postgresql://"))
SEGURO = os.getenv("AMBIENTE", "producao") != "dev"  # cookie só por HTTPS em produção
COOKIE = "mm_sessao"
DIAS_MANTIDO = 60
HORAS_SEM_MANTER = 12
MAX_ERROS_IP, MAX_ERROS_TOTAL, JANELA_ERROS = 5, 20, 600  # 5 por IP / 20 no total em 10 min
PASTA = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__, static_folder=os.path.join(PASTA, "static"), static_url_path="")


# ---------------------------------------------------------------- banco de dados
def conectar():
    if USA_PG:
        import psycopg
        from psycopg.rows import dict_row

        return psycopg.connect(URL_BANCO, row_factory=dict_row)
    caminho = URL_BANCO.replace("sqlite:///", "", 1)
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row
    return con


def db():
    if "db" not in g:
        g.db = conectar()
    return g.db


def _sql(sql):
    return sql.replace("?", "%s") if USA_PG else sql


def um(sql, params=()):
    r = db().execute(_sql(sql), params).fetchone()
    return dict(r) if r else None


def todos(sql, params=()):
    return [dict(r) for r in db().execute(_sql(sql), params).fetchall()]


def executa(sql, params=()):
    db().execute(_sql(sql), params)
    db().commit()


@app.teardown_appcontext
def fechar_banco(_erro):
    con = g.pop("db", None)
    if con is not None:
        con.close()


def cfg_get(chave):
    r = um("SELECT valor FROM config WHERE chave = ?", (chave,))
    return r["valor"] if r else None


def cfg_set(chave, valor):
    executa(
        "INSERT INTO config (chave, valor) VALUES (?, ?) "
        "ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
        (chave, valor),
    )


# ---------------------------------------------------------------- senha
def hash_senha(senha, sal=None):
    sal = sal or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), 300_000).hex()
    return f"pbkdf2${sal}${h}"


def confere_senha(senha, guardado):
    try:
        _, sal, h = guardado.split("$")
    except (ValueError, AttributeError):
        return False
    novo = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), 300_000).hex()
    return hmac.compare_digest(novo, h)


def iniciar():
    """Cria as tabelas e define a senha inicial (só na primeira vez)."""
    with app.app_context():
        executa("CREATE TABLE IF NOT EXISTS config (chave TEXT PRIMARY KEY, valor TEXT NOT NULL)")
        executa(
            "CREATE TABLE IF NOT EXISTS sessoes ("
            "id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL, nome TEXT NOT NULL, "
            "tipo TEXT NOT NULL, ip TEXT, criado_em BIGINT NOT NULL, ultimo_uso BIGINT NOT NULL, "
            "expira_em BIGINT NOT NULL, mantido INTEGER NOT NULL)"
        )
        executa("CREATE TABLE IF NOT EXISTS tentativas (ip TEXT NOT NULL, quando BIGINT NOT NULL)")
        inicial = os.getenv("SENHA_INICIAL")
        if not cfg_get("senha_hash") or os.getenv("RESETAR_SENHA") == "sim":
            if not inicial:
                raise RuntimeError(
                    "Defina a variável de ambiente SENHA_INICIAL (a senha do sistema) antes de iniciar."
                )
            cfg_set("senha_hash", hash_senha(inicial))
            executa("DELETE FROM sessoes")  # senha nova: todo mundo precisa entrar de novo


# ---------------------------------------------------------------- utilidades
def agora():
    return int(time.time())


def ip_cliente():
    # Atrás do proxy da hospedagem, o IP real vem neste cabeçalho (usado só para exibir
    # e para o limite de tentativas; por isso também existe um limite total).
    xf = request.headers.get("X-Forwarded-For", "")
    return (xf.split(",")[0].strip() if xf else request.remote_addr) or "?"


def descrever_aparelho(ua):
    ua = ua or ""
    if "iPhone" in ua:
        so = "iPhone"
    elif "iPad" in ua:
        so = "iPad"
    elif "Android" in ua:
        so = "Android"
    elif "Windows" in ua:
        so = "Windows"
    elif "Mac OS X" in ua or "Macintosh" in ua:
        so = "Mac"
    elif "Linux" in ua:
        so = "Linux"
    else:
        so = "Aparelho"
    if "Edg/" in ua:
        nav = "Edge"
    elif "Firefox" in ua:
        nav = "Firefox"
    elif "Chrome" in ua or "CriOS" in ua:
        nav = "Chrome"
    elif "Safari" in ua:
        nav = "Safari"
    else:
        nav = "navegador"
    return f"{so} - {nav}"


def duracao(mantido):
    return DIAS_MANTIDO * 86400 if mantido else HORAS_SEM_MANTER * 3600


def bloqueado(ip):
    desde = agora() - JANELA_ERROS
    por_ip = um("SELECT COUNT(*) AS n FROM tentativas WHERE ip = ? AND quando > ?", (ip, desde))["n"]
    total = um("SELECT COUNT(*) AS n FROM tentativas WHERE quando > ?", (desde,))["n"]
    return por_ip >= MAX_ERROS_IP or total >= MAX_ERROS_TOTAL


def sessao_atual():
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    th = hashlib.sha256(token.encode()).hexdigest()
    s = um("SELECT * FROM sessoes WHERE token_hash = ?", (th,))
    if not s or s["expira_em"] < agora():
        return None
    if agora() - s["ultimo_uso"] >= 60:  # renova no máximo 1 vez por minuto
        s["ultimo_uso"] = agora()
        s["expira_em"] = agora() + duracao(s["mantido"])
        executa("UPDATE sessoes SET ultimo_uso = ?, expira_em = ? WHERE id = ?",
                (s["ultimo_uso"], s["expira_em"], s["id"]))
        if s["mantido"]:
            g.renovar_cookie = token  # estende também o cookie no aparelho
    return s


def exige_login(f):
    @wraps(f)
    def interno(*a, **k):
        s = sessao_atual()
        if not s:
            return jsonify(erro="Faça login para continuar."), 401
        g.sessao = s
        return f(*a, **k)

    return interno


def por_cookie(resp, token, mantido):
    resp.set_cookie(
        COOKIE, token, max_age=DIAS_MANTIDO * 86400 if mantido else None,
        httponly=True, secure=SEGURO, samesite="Lax", path="/",
    )
    return resp


@app.after_request
def cabecalhos(resp):
    if getattr(g, "renovar_cookie", None):
        por_cookie(resp, g.renovar_cookie, True)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    if request.path.startswith("/api/") or request.path == "/":
        resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------------------------------------------------------------- rotas
@app.get("/")
def pagina_inicial():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/saude")
def saude():
    return jsonify(ok=True)


@app.post("/api/login")
def login():
    d = request.get_json(silent=True) or {}
    senha = str(d.get("senha", ""))
    manter = bool(d.get("manter"))
    nome = str(d.get("nome") or "").strip()[:40]
    ip = ip_cliente()
    if bloqueado(ip):
        return jsonify(erro="Muitas tentativas erradas. Aguarde alguns minutos e tente de novo."), 429
    if not confere_senha(senha, cfg_get("senha_hash")):
        executa("INSERT INTO tentativas (ip, quando) VALUES (?, ?)", (ip, agora()))
        return jsonify(erro="Senha incorreta."), 401
    executa("DELETE FROM tentativas WHERE ip = ?", (ip,))
    executa("DELETE FROM sessoes WHERE expira_em < ?", (agora(),))
    ua = request.headers.get("User-Agent", "")
    tipo = descrever_aparelho(ua)
    token = secrets.token_urlsafe(32)
    sid = secrets.token_hex(8)
    executa(
        "INSERT INTO sessoes (id, token_hash, nome, tipo, ip, criado_em, ultimo_uso, expira_em, mantido) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (sid, hashlib.sha256(token.encode()).hexdigest(), nome or tipo, tipo, ip,
         agora(), agora(), agora() + duracao(manter), 1 if manter else 0),
    )
    return por_cookie(jsonify(ok=True, sessao=sid, nome=nome or tipo), token, manter)


@app.get("/api/eu")
@exige_login
def eu():
    return jsonify(ok=True, sessao=g.sessao["id"], nome=g.sessao["nome"])


@app.post("/api/logout")
@exige_login
def logout():
    executa("DELETE FROM sessoes WHERE id = ?", (g.sessao["id"],))
    resp = jsonify(ok=True)
    resp.delete_cookie(COOKIE, path="/")
    return resp


@app.get("/api/dispositivos")
@exige_login
def dispositivos():
    linhas = todos("SELECT * FROM sessoes WHERE expira_em >= ? ORDER BY ultimo_uso DESC", (agora(),))
    return jsonify(dispositivos=[
        {"id": s["id"], "nome": s["nome"], "tipo": s["tipo"], "ip": s["ip"],
         "criado_em": s["criado_em"], "ultimo_uso": s["ultimo_uso"],
         "mantido": bool(s["mantido"]), "atual": s["id"] == g.sessao["id"]}
        for s in linhas
    ])


@app.delete("/api/dispositivos/<sid>")
@exige_login
def desconectar(sid):
    executa("DELETE FROM sessoes WHERE id = ?", (sid,))
    resp = jsonify(ok=True, era_este=sid == g.sessao["id"])
    if sid == g.sessao["id"]:
        resp.delete_cookie(COOKIE, path="/")
    return resp


@app.post("/api/dispositivos/sair-outros")
@exige_login
def sair_outros():
    executa("DELETE FROM sessoes WHERE id <> ?", (g.sessao["id"],))
    return jsonify(ok=True)


@app.post("/api/senha")
@exige_login
def trocar_senha():
    d = request.get_json(silent=True) or {}
    atual, nova = str(d.get("atual", "")), str(d.get("nova", ""))
    if not confere_senha(atual, cfg_get("senha_hash")):
        return jsonify(erro="A senha atual está incorreta."), 401
    if len(nova) < 6:
        return jsonify(erro="A nova senha precisa ter pelo menos 6 caracteres."), 400
    cfg_set("senha_hash", hash_senha(nova))
    executa("DELETE FROM sessoes WHERE id <> ?", (g.sessao["id"],))  # desconecta os outros aparelhos
    return jsonify(ok=True)


iniciar()

if __name__ == "__main__":
    app.run(debug=os.getenv("AMBIENTE") == "dev", port=int(os.getenv("PORT", "5000")))
