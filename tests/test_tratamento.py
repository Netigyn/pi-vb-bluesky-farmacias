"""Testes das regras de privacidade (coletor) e de classificação (filtro).

Usam apenas frases inventadas: nenhum dado real de pessoas.
Rodar na raiz do repositório:  python3 -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "coleta"))

import coletor  # noqa: E402
import filtrar  # noqa: E402


class MascarasDePrivacidade(unittest.TestCase):
    def test_links_com_e_sem_http(self):
        for texto in ("veja https://exemplo.com.br/promo agora",
                      "veja www.exemplo.com.br agora",
                      "veja exemplo.com.br/promo agora"):
            with self.subTest(texto=texto):
                saida = coletor.limpar(texto)
                self.assertIn("[link]", saida)
                self.assertNotIn("exemplo", saida)

    def test_email_usuario_e_dominio_bluesky(self):
        saida = coletor.limpar("fale com ana@exemplo.com ou @maria.bsky.social e joao.bsky.social")
        self.assertNotIn("ana@", saida)
        self.assertNotIn("maria", saida)
        self.assertNotIn("joao", saida)
        self.assertIn("[email]", saida)

    def test_cpf_e_telefone(self):
        saida = coletor.limpar("cpf 123.456.789-09 e tel (62) 99999-1234")
        self.assertNotIn("123.456.789", saida)
        self.assertNotIn("99999", saida)

    def test_tabulacao_e_quebra_de_linha_viram_espaco(self):
        self.assertEqual(coletor.limpar("a\tb\n\nc   d"), "a b c d")

    def test_texto_comum_nao_e_alterado(self):
        frase = "o remédio ficou muito caro, será que dá 2/3 do salário?"
        self.assertEqual(coletor.limpar(frase), frase)


class CodigoDeAutor(unittest.TestCase):
    def test_mesmo_valor_mesmo_codigo_e_salt_muda_o_codigo(self):
        a = coletor.codigo(b"salt-1", "did:plc:exemplo")
        self.assertEqual(a, coletor.codigo(b"salt-1", "did:plc:exemplo"))
        self.assertNotEqual(a, coletor.codigo(b"salt-2", "did:plc:exemplo"))
        self.assertEqual(len(a), 20)
        self.assertNotIn("exemplo", a)


class ClassificacaoDoFiltro(unittest.TestCase):
    def test_assuntos(self):
        casos = {
            "o remédio está muito caro na farmácia": "preco",
            "está faltando remédio de pressão na farmácia": "falta",
            "o atendimento da farmácia foi péssimo": "atendimento",
            "a farmácia faz entrega rápida": "entrega",
            "farmácia 24 horas perto de casa": "proximidade_horario",
            "o programa farmácia popular distribui remédio": "farmacia_popular",
        }
        for texto, esperado in casos.items():
            with self.subTest(texto=texto):
                self.assertIn(esperado, filtrar.assuntos_de(texto))

    def test_cara_de_rosto_nao_e_preco(self):
        self.assertNotIn("preco", filtrar.assuntos_de("que cara de pau, passei na farmácia"))

    def test_assunto_sem_remedio_ou_farmacia_e_descartado(self):
        self.assertEqual(filtrar.assuntos_de("o preço da gasolina subiu de novo"), [])

    def test_tipo(self):
        self.assertEqual(filtrar.tipo_de("o governo e o presidente falaram do remédio"), "politica")
        self.assertEqual(filtrar.tipo_de("confira a oferta de remédio [link]"), "noticia_anuncio")
        self.assertEqual(filtrar.tipo_de("paguei caro no remédio hoje"), "relato")

    def test_tratar_mantem_so_o_que_tem_assunto_e_mascara_dominio(self):
        linhas = [
            {"id": "1", "texto": "remédio caro demais, veja loja.com.br/oferta"},
            {"id": "2", "texto": "bom dia a todos"},
        ]
        finais = filtrar.tratar(linhas)
        self.assertEqual([l["id"] for l in finais], ["1"])
        self.assertIn("[link]", finais[0]["texto"])
        self.assertNotIn("loja.com.br", finais[0]["texto"])
        self.assertEqual(finais[0]["tipo"], "noticia_anuncio")


if __name__ == "__main__":
    unittest.main()
