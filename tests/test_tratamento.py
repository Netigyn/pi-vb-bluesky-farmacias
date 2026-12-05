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


def _registro(id_, autor, texto, data="2026-10-01", hora=10, termos=("a",), assuntos=("preco",)):
    return {"id": id_, "autor": autor, "texto": texto, "data": data, "hora": hora,
            "termos": set(termos), "assuntos": set(assuntos)}


class RemocaoDeRepetidas(unittest.TestCase):
    def test_mesmo_autor_e_mesmo_texto_fica_so_a_mais_antiga(self):
        antiga = _registro("1", "A", "remédio caro", data="2026-10-01")
        nova = _registro("2", "A", "remédio caro", data="2026-10-05")
        unicos, repetidas = coletor.remover_repetidas([nova, antiga])
        self.assertEqual(repetidas, 1)
        self.assertEqual([r["id"] for r in unicos], ["1"])

    def test_maiuscula_e_minuscula_contam_como_o_mesmo_texto(self):
        unicos, repetidas = coletor.remover_repetidas([
            _registro("1", "A", "Remédio Caro"), _registro("2", "A", "remédio caro", hora=11)])
        self.assertEqual((len(unicos), repetidas), (1, 1))

    def test_autor_diferente_ou_texto_diferente_nao_e_repetida(self):
        unicos, repetidas = coletor.remover_repetidas([
            _registro("1", "A", "remédio caro"),
            _registro("2", "B", "remédio caro"),
            _registro("3", "A", "remédio barato")])
        self.assertEqual((len(unicos), repetidas), (3, 0))

    def test_termos_e_assuntos_da_repetida_sao_somados(self):
        unicos, _ = coletor.remover_repetidas([
            _registro("1", "A", "falta remédio", termos=("t1",), assuntos=("falta",)),
            _registro("2", "A", "falta remédio", hora=11, termos=("t2",), assuntos=("preco",))])
        self.assertEqual(unicos[0]["termos"], {"t1", "t2"})
        self.assertEqual(unicos[0]["assuntos"], {"falta", "preco"})

    def test_rodar_duas_vezes_da_o_mesmo_resultado(self):
        entrada = [_registro("1", "A", "x"), _registro("2", "A", "x", hora=11),
                   _registro("3", "B", "y")]
        primeira, _ = coletor.remover_repetidas(entrada)
        segunda, repetidas = coletor.remover_repetidas(primeira)
        self.assertEqual(repetidas, 0)
        self.assertEqual([r["id"] for r in primeira], [r["id"] for r in segunda])


if __name__ == "__main__":
    unittest.main()
