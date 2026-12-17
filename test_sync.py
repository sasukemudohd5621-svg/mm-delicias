"""Testes da sincronização de dados. Rode com:  python -m unittest -v"""
import os
import tempfile
import unittest

_dir = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_dir}/teste_sync.db")
os.environ.setdefault("AMBIENTE", "dev")
os.environ.setdefault("SENHA_INICIAL", "senha-de-teste")

import app as servidor  # noqa: E402


def logar(ip="1.1.1.1"):
    c = servidor.app.test_client()
    r = c.post("/api/login", json={"senha": "senha-de-teste", "manter": False}, headers={"X-Forwarded-For": ip})
    assert r.status_code == 200, r.get_json()
    return c


def enviar(c, mud, desde=0):
    r = c.post("/api/sync", json={"desde": desde, "mudancas": mud})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def reg(col, id_, dados, base=None):
    return {"col": col, "id": id_, "dados": dados, "base": base}


def produto(estoque, subs=None, pend=0):
    return {"nome": "Lata", "preco": 700, "estoque": estoque, "ativo": 1, "subs": subs or [], "pend": pend, "ord": 0}


def dado(r, col, id_):
    return next(x["dados"] for x in r["registros"] if x["col"] == col and x["id"] == id_)


class TesteSync(unittest.TestCase):
    def setUp(self):
        with servidor.app.app_context():
            servidor.executa("DELETE FROM registros")
            servidor.executa("DELETE FROM tentativas")
            servidor.cfg_set("senha_hash", servidor.hash_senha("senha-de-teste"))  # outros testes trocam a senha

    def test_exige_login(self):
        c = servidor.app.test_client()
        self.assertEqual(c.post("/api/sync", json={"desde": 0, "mudancas": []}).status_code, 401)
        self.assertEqual(c.get("/api/versao").status_code, 401)

    def test_criar_ler_e_apagar(self):
        a, b = logar(), logar("2.2.2.2")
        r = enviar(a, [reg("gastos", "g1", {"ts": 1, "local": "Mercado", "valor": 12900})])
        self.assertEqual(dado(r, "gastos", "g1")["local"], "Mercado")
        lido = enviar(b, [])  # outro aparelho lê tudo
        self.assertEqual(dado(lido, "gastos", "g1")["valor"], 12900)
        r2 = enviar(a, [reg("gastos", "g1", None, {"ts": 1})], desde=r["versao"] - 1_000_000)
        self.assertIsNone(dado(r2, "gastos", "g1"))  # o aparelho B fica sabendo que foi apagado

    def test_estoque_soma_vendas_de_dois_aparelhos(self):
        a, b = logar(), logar("2.2.2.2")
        enviar(a, [reg("produtos", "p-lata", produto(10))])
        enviar(a, [reg("produtos", "p-lata", produto(9), produto(10))])   # A vendeu 1
        r = enviar(b, [reg("produtos", "p-lata", produto(8), produto(10))])  # B vendeu 2, sem ter visto a venda de A
        self.assertEqual(dado(r, "produtos", "p-lata")["estoque"], 7)

    def test_subdivisoes_e_pendencias_somam(self):
        a, b = logar(), logar("2.2.2.2")
        base = produto(20, [{"nome": "Coca", "qtd": 10}, {"nome": "Pepsi", "qtd": 10}])
        enviar(a, [reg("produtos", "p-lata", base)])
        a_novo = produto(19, [{"nome": "Coca", "qtd": 9}, {"nome": "Pepsi", "qtd": 10}])
        b_novo = produto(18, [{"nome": "Coca", "qtd": 10}, {"nome": "Pepsi", "qtd": 8}])
        enviar(a, [reg("produtos", "p-lata", a_novo, base)])
        r = enviar(b, [reg("produtos", "p-lata", b_novo, base)])
        d = dado(r, "produtos", "p-lata")
        self.assertEqual({s["nome"]: s["qtd"] for s in d["subs"]}, {"Coca": 9, "Pepsi": 8})
        self.assertEqual(d["estoque"], 17)

    def test_aparelho_novo_nao_sobrescreve_o_servidor(self):
        a, b = logar(), logar("2.2.2.2")
        enviar(a, [reg("produtos", "p-lata", produto(10))])
        r = enviar(b, [reg("produtos", "p-lata", produto(0), None)])  # base vazia: não apaga o estoque real
        self.assertEqual(dado(r, "produtos", "p-lata")["estoque"], 10)

    def test_campos_diferentes_de_aparelhos_diferentes(self):
        a, b = logar(), logar("2.2.2.2")
        base = produto(10)
        enviar(a, [reg("produtos", "p-lata", base)])
        enviar(a, [reg("produtos", "p-lata", {**base, "preco": 800}, base)])           # A mudou o preço
        r = enviar(b, [reg("produtos", "p-lata", {**base, "ativo": 0}, base)])           # B removeu o produto
        d = dado(r, "produtos", "p-lata")
        self.assertEqual((d["preco"], d["ativo"]), (800, 0))

    def test_so_devolve_o_que_mudou_desde(self):
        a = logar()
        r1 = enviar(a, [reg("gastos", "g1", {"ts": 1})])
        r2 = enviar(a, [reg("gastos", "g2", {"ts": 2})], desde=r1["versao"])
        self.assertEqual([x["id"] for x in r2["registros"]], ["g2"])

    def test_pedidos_invalidos(self):
        a = logar()
        for mud in ([{"col": "outra", "id": "x", "dados": {}}], [{"col": "gastos", "id": "", "dados": {}}],
                    [{"col": "gastos", "id": "x", "dados": "texto"}]):
            self.assertEqual(a.post("/api/sync", json={"desde": 0, "mudancas": mud}).status_code, 400)
        self.assertEqual(a.post("/api/sync", json={"desde": "abc", "mudancas": []}).status_code, 400)

    def test_versao_sobe_quando_ha_novidade(self):
        a = logar()
        v0 = a.get("/api/versao").get_json()["versao"]
        enviar(a, [reg("gastos", "g1", {"ts": 1})])
        self.assertGreater(a.get("/api/versao").get_json()["versao"], v0)


if __name__ == "__main__":
    unittest.main()


class TesteApp(unittest.TestCase):
    """Arquivos que fazem o site virar aplicativo (PWA)."""

    def test_manifesto_icones_e_service_worker(self):
        import json
        c = servidor.app.test_client()
        m = c.get("/manifest.json")
        self.assertEqual(m.status_code, 200)
        dados = json.loads(m.data)
        self.assertEqual(dados["display"], "standalone")
        for ic in dados["icons"]:
            self.assertEqual(c.get(ic["src"]).status_code, 200, ic["src"])
        self.assertEqual(c.get("/icon-180.png").status_code, 200)
        sw = c.get("/sw.js")
        self.assertEqual(sw.status_code, 200)
        self.assertIn("javascript", sw.mimetype)
        self.assertEqual(sw.headers["Cache-Control"], "no-store")
        self.assertIn(b'rel="manifest"', c.get("/").data)


class TesteVersao(unittest.TestCase):
    """Versão do app e lista de novidades."""

    def test_versao_vem_do_changelog_e_entra_na_pagina(self):
        import json
        c = servidor.app.test_client()
        with open(os.path.join(servidor.PASTA, "changelog.json"), encoding="utf-8") as f:
            notas = json.load(f)["notas"]
        info = c.get("/api/app").get_json()  # público: funciona antes do login
        self.assertEqual(info["versao"], notas[0]["versao"])
        self.assertEqual(len(info["notas"]), len(notas))
        pagina = c.get("/").data.decode("utf-8")
        self.assertIn(f'const APP_VERSAO="{notas[0]["versao"]}"', pagina)
        self.assertNotIn("__APP_VERSAO__\"; //", pagina.replace('"__APP_VERSAO__"', "").split("const APP_VERSAO")[0])

    def test_changelog_bem_formado(self):
        import json
        with open(os.path.join(servidor.PASTA, "changelog.json"), encoding="utf-8") as f:
            notas = json.load(f)["notas"]
        vistos = set()
        for n in notas:
            self.assertRegex(n["versao"], r"^\d+\.\d+\.\d+$")
            self.assertNotIn(n["versao"], vistos)
            vistos.add(n["versao"])
            self.assertTrue(n["titulo"] and n["itens"])
        ordem = [tuple(map(int, n["versao"].split("."))) for n in notas]
        self.assertEqual(ordem, sorted(ordem, reverse=True))  # a mais nova fica no topo

    def test_versao_do_app_vai_junto_do_aviso_de_dados(self):
        a = logar()
        self.assertEqual(a.get("/api/versao").get_json()["app"], servidor.APP_VERSAO)


class TesteNovasColecoes(unittest.TestCase):
    def setUp(self):
        with servidor.app.app_context():
            servidor.executa("DELETE FROM registros")
            servidor.executa("DELETE FROM tentativas")
            servidor.cfg_set("senha_hash", servidor.hash_senha("senha-de-teste"))  # outros testes trocam a senha

    def test_caixa_contagens_e_desperdicios_sincronizam(self):
        a, b = logar(), logar("3.3.3.3")
        enviar(a, [reg("caixa", "m1", {"id": "m1", "ts": 1, "tipo": "inicial", "valor": 10000}),
                   reg("contagens", "c1", {"id": "c1", "ts": 2, "total": 10000, "qtds": {"5000": 2}}),
                   reg("desperdicios", "w1", {"id": "w1", "ts": 3, "valor": 250, "qtd": 1})])
        r = enviar(b, [])
        self.assertEqual(dado(r, "caixa", "m1")["valor"], 10000)
        self.assertEqual(dado(r, "contagens", "c1")["qtds"], {"5000": 2})
        self.assertEqual(dado(r, "desperdicios", "w1")["valor"], 250)

    def test_produto_guarda_custo(self):
        a = logar()
        r = enviar(a, [reg("produtos", "p-fritos", {**produto(10), "nome": "Fritos", "custo": 200})])
        self.assertEqual(dado(r, "produtos", "p-fritos")["custo"], 200)


class TesteSubdivisoes(unittest.TestCase):
    def setUp(self):
        with servidor.app.app_context():
            servidor.executa("DELETE FROM registros")
            servidor.executa("DELETE FROM tentativas")
            servidor.cfg_set("senha_hash", servidor.hash_senha("senha-de-teste"))

    def test_custo_da_subdivisao_sobrevive_a_vendas_simultaneas(self):
        # o app manda o custo de cada subdivisão no campo custosSub do produto
        a, b = logar(), logar("4.4.4.4")
        cs = {"Coca": 400, "Pepsi": 300}
        base = {**produto(20, [{"nome": "Coca", "qtd": 10}, {"nome": "Pepsi", "qtd": 10}]), "custosSub": cs}
        enviar(a, [reg("produtos", "p-lata", base)])
        a_novo = {**produto(19, [{"nome": "Coca", "qtd": 9}, {"nome": "Pepsi", "qtd": 10}]), "custosSub": cs}
        b_novo = {**produto(19, [{"nome": "Coca", "qtd": 10}, {"nome": "Pepsi", "qtd": 9}]), "custosSub": cs}
        enviar(a, [reg("produtos", "p-lata", a_novo, base)])
        r = enviar(b, [reg("produtos", "p-lata", b_novo, base)])
        d = dado(r, "produtos", "p-lata")
        self.assertEqual({s["nome"]: s["qtd"] for s in d["subs"]}, {"Coca": 9, "Pepsi": 9})
        self.assertEqual(d["custosSub"], cs)
