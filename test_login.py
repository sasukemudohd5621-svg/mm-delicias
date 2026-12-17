"""Testes do login. Rode com:  python -m unittest -v"""
import os
import tempfile
import unittest

_dir = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite:///{_dir}/teste.db", AMBIENTE="dev", SENHA_INICIAL="senha-de-teste")

import app as servidor  # noqa: E402

CEL = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"}
PC = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120 Safari/537.36"}


def entrar(cli, senha="senha-de-teste", manter=False, nome="", cab=CEL, ip="1.1.1.1"):
    return cli.post("/api/login", json={"senha": senha, "manter": manter, "nome": nome},
                    headers={**cab, "X-Forwarded-For": ip})


class TesteLogin(unittest.TestCase):
    def setUp(self):
        with servidor.app.app_context():
            servidor.executa("DELETE FROM sessoes")
            servidor.executa("DELETE FROM tentativas")
            servidor.cfg_set("senha_hash", servidor.hash_senha("senha-de-teste"))

    def cliente(self):
        return servidor.app.test_client()

    def test_sem_login_bloqueia(self):
        c = self.cliente()
        self.assertEqual(c.get("/api/dispositivos").status_code, 401)
        self.assertEqual(c.get("/api/eu").status_code, 401)

    def test_senha_errada_e_certa(self):
        c = self.cliente()
        self.assertEqual(entrar(c, "errada").status_code, 401)
        r = entrar(c)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.get("/api/eu").status_code, 200)

    def test_manter_login_define_validade_do_cookie(self):
        a, b = self.cliente(), self.cliente()
        sem = entrar(a, manter=False).headers["Set-Cookie"]
        com = entrar(b, manter=True).headers["Set-Cookie"]
        self.assertNotIn("Max-Age", sem)
        self.assertIn("Max-Age=5184000", com)  # 60 dias
        self.assertIn("HttpOnly", com)
        with servidor.app.app_context():
            linhas = servidor.todos("SELECT mantido, expira_em, criado_em FROM sessoes ORDER BY mantido")
        self.assertEqual(linhas[0]["expira_em"] - linhas[0]["criado_em"], 12 * 3600)
        self.assertEqual(linhas[1]["expira_em"] - linhas[1]["criado_em"], 60 * 86400)

    def test_token_nao_fica_guardado_em_texto(self):
        c = self.cliente()
        entrar(c)
        token = c.get_cookie("mm_sessao").value
        with servidor.app.app_context():
            ths = [s["token_hash"] for s in servidor.todos("SELECT token_hash FROM sessoes")]
        self.assertNotIn(token, ths)

    def test_lista_e_desconecta_dispositivos(self):
        cel, pc = self.cliente(), self.cliente()
        entrar(cel, nome="Celular da Maria", manter=True)
        entrar(pc, cab=PC, ip="2.2.2.2")
        lista = pc.get("/api/dispositivos").get_json()["dispositivos"]
        self.assertEqual(len(lista), 2)
        nomes = {d["nome"]: d for d in lista}
        self.assertTrue(nomes["Windows - Chrome"]["atual"])
        self.assertFalse(nomes["Celular da Maria"]["atual"])
        self.assertTrue(nomes["Celular da Maria"]["mantido"])
        self.assertEqual(nomes["Celular da Maria"]["tipo"], "Android - Chrome")
        r = pc.delete(f"/api/dispositivos/{nomes['Celular da Maria']['id']}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(cel.get("/api/eu").status_code, 401)  # o celular foi desconectado
        self.assertEqual(pc.get("/api/eu").status_code, 200)

    def test_sair_dos_outros_e_logout(self):
        a, b, c = self.cliente(), self.cliente(), self.cliente()
        for x in (a, b, c):
            entrar(x)
        self.assertEqual(a.post("/api/dispositivos/sair-outros").status_code, 200)
        self.assertEqual(b.get("/api/eu").status_code, 401)
        self.assertEqual(c.get("/api/eu").status_code, 401)
        self.assertEqual(a.post("/api/logout").status_code, 200)
        self.assertEqual(a.get("/api/eu").status_code, 401)

    def test_bloqueio_apos_muitos_erros(self):
        c = self.cliente()
        for _ in range(5):
            self.assertEqual(entrar(c, "x").status_code, 401)
        self.assertEqual(entrar(c, "x").status_code, 429)
        self.assertEqual(entrar(c, "senha-de-teste").status_code, 429)  # nem a certa entra enquanto bloqueado
        self.assertEqual(entrar(c, "senha-de-teste", ip="9.9.9.9").status_code, 200)  # outro IP segue livre

    def test_trocar_senha(self):
        a, b = self.cliente(), self.cliente()
        entrar(a)
        entrar(b)
        self.assertEqual(a.post("/api/senha", json={"atual": "errada", "nova": "NovaSenha1"}).status_code, 401)
        self.assertEqual(a.post("/api/senha", json={"atual": "senha-de-teste", "nova": "123"}).status_code, 400)
        self.assertEqual(a.post("/api/senha", json={"atual": "senha-de-teste", "nova": "NovaSenha1"}).status_code, 200)
        self.assertEqual(b.get("/api/eu").status_code, 401)  # outros aparelhos saem
        self.assertEqual(a.get("/api/eu").status_code, 200)
        self.assertEqual(entrar(self.cliente(), "senha-de-teste").status_code, 401)
        self.assertEqual(entrar(self.cliente(), "NovaSenha1").status_code, 200)

    def test_senha_nao_fica_em_texto_no_banco(self):
        with servidor.app.app_context():
            h = servidor.cfg_get("senha_hash")
        self.assertTrue(h.startswith("pbkdf2$"))
        self.assertNotIn("senha-de-teste", h)


if __name__ == "__main__":
    unittest.main()
