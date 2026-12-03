#!/usr/bin/env python3
"""Tratamento do PI V-B: separa as publicações que falam mesmo do tema.

Lê o arquivo bruto mais recente (dados/publicacoes_*.tsv), que não é alterado,
e grava tratadas_*.tsv só com as publicações em que o sinal do assunto aparece
PERTO de uma palavra de remédio ou farmácia. Também marca o tipo de cada uma.
As regras usam palavras-chave: são aproximadas e precisam ser conferidas por amostra.
"""
import csv
import glob
import os
import random
import re
import textwrap
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

PASTA = Path(os.environ.get("PIVB_PASTA") or Path(__file__).resolve().parent.parent)
DADOS = PASTA / "dados"

REMEDIO = r"\b(?:remedios?|medicamentos?|medicacao|genericos?)\b"
FARMACIA = r"\b(?:farmacias?|drogarias?)\b"
LUGAR = rf"(?:{REMEDIO}|{FARMACIA})"

# assunto: (sinal, palavra de contexto, máximo de palavras entre os dois)
REGRAS = {
    "preco": (
        r"\b(?:precos?|caro|caros|carissim\w+|barat\w+|descontos?|promocao|promocoes|promos?|"
        r"reais|custa\w*|custou|paguei|pagar|pagando|gastei|gasto|gastando)\b|"
        # "cara" sozinho quase sempre é rosto ou pessoa: só vale depois destas palavras
        r"\b(?:ta|esta|estao|muito|mto|tao|mais|super|bem|ficou|fica) caras?\b(?! de\b)",
        LUGAR, 8),
    "falta": (
        r"\b(?:em falta|falta de|faltando|sem estoque|esgotad\w+|"
        r"nao (?:achei|acho|achava|encontro|encontrei|consigo (?:achar|encontrar|comprar))|"
        r"nao (?:tem|tinha)\b(?! como| que| nada| nem))\b",
        LUGAR, 5),
    "atendimento": (
        r"\b(?:atendimento|atendentes?|atendid[oa]|atendeu|farmaceutic[oa]s?|filas?|demor\w+)\b",
        FARMACIA, 8),
    "entrega": (r"\b(?:entreg\w+|delivery|motoboy|tele ?entrega)\b", LUGAR, 8),
    "proximidade_horario": (
        r"\b(?:perto|pertinho|proxim[ao]|24 ?h|24 ?horas|madrugada|plantao|aberta)\b",
        FARMACIA, 6),
}

POLITICA = re.compile(
    r"\b(?:lula|bolsonaro|vot[aeo]\w*|eleic\w+|eleitor\w*|governo|candidat\w+|presidente|"
    r"deputad\w+|senador\w*|prefeit\w+|politic\w+|campanha)\b")
NOTICIA = re.compile(r"\[link\]|\b(?:anvisa|anuncia\w*|confira|saiba mais|leia mais)\b")
LINK_SEM_HTTP = re.compile(r"\b(?:[\w-]+\.)+[a-z]{2,}/\S*", re.I)


def normalizar(texto):
    sem_acento = unicodedata.normalize("NFKD", texto.lower())
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return sem_acento.replace("r$", " reais ")


def perto(texto, sinal, contexto, maximo):
    meio = rf"(?:\W+\w+){{0,{maximo}}}?\W+"
    return bool(re.search(rf"(?:{sinal}){meio}(?:{contexto})", texto)
                or re.search(rf"(?:{contexto}){meio}(?:{sinal})", texto))


def assuntos_de(texto):
    normal = normalizar(texto)
    achados = [nome for nome, regra in REGRAS.items() if perto(normal, *regra)]
    if re.search(r"\bfarmacia popular\b", normal):
        achados.append("farmacia_popular")
    return sorted(achados)


def tipo_de(texto):
    normal = normalizar(texto)
    if POLITICA.search(normal):
        return "politica"
    if NOTICIA.search(normal):
        return "noticia_anuncio"
    return "relato"


def tratar(linhas):
    finais = []
    for linha in linhas:
        texto = LINK_SEM_HTTP.sub("[link]", linha["texto"])
        assuntos = assuntos_de(texto)
        if assuntos:
            finais.append({**linha, "texto": texto,
                           "assuntos": "|".join(assuntos), "tipo": tipo_de(texto)})
    return finais


def main():
    arquivos = glob.glob(str(DADOS / "publicacoes_*.tsv"))
    if not arquivos:
        raise SystemExit(f"Nenhum arquivo bruto em {DADOS}")
    bruto = max(arquivos)
    with open(bruto, encoding="utf-8") as f:
        leitor = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        colunas = leitor.fieldnames + ["tipo"]
        linhas = list(leitor)
    finais = tratar(linhas)

    destino = DADOS / f"tratadas_{datetime.now():%Y%m%d_%H%M%S}.tsv"
    with open(destino, "w", encoding="utf-8", newline="") as f:
        f.write("\t".join(colunas) + "\n")
        for linha in finais:
            f.write("\t".join(linha[c] for c in colunas) + "\n")

    print(f"Lidas: {len(linhas)}   Mantidas: {len(finais)}   "
          f"Descartadas: {len(linhas) - len(finais)}\n")
    contagem = Counter((a, l["tipo"]) for l in finais for a in l["assuntos"].split("|"))
    totais = Counter(a for l in finais for a in l["assuntos"].split("|"))
    print(f"{'assunto':<22}{'total':>7}{'relato':>8}{'notícia':>9}{'política':>10}")
    for assunto, total in totais.most_common():
        print(f"{assunto:<22}{total:>7}{contagem[assunto, 'relato']:>8}"
              f"{contagem[assunto, 'noticia_anuncio']:>9}{contagem[assunto, 'politica']:>10}")

    for assunto in ("preco", "falta"):
        relatos = [l for l in finais
                   if assunto in l["assuntos"].split("|") and l["tipo"] == "relato"]
        print(f"\n===== amostra de relatos: {assunto} =====")
        for n, linha in enumerate(random.sample(relatos, min(5, len(relatos))), 1):
            print(textwrap.fill(f"{n}. {linha['texto']}", 120))
    print(f"\nArquivo: {destino}")


if __name__ == "__main__":
    main()
