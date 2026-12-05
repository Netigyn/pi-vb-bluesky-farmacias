#!/usr/bin/env python3
"""Coletor do PI V-B: publicações em português do Bluesky sobre farmácias e remédios.

- Usa a busca oficial da API, com senha de app digitada no terminal.
- Percorre o último ano em janelas de 30 dias (e divide a janela quando lota).
- Não grava nome, usuário, DID nem endereço da publicação: só códigos (HMAC com salt).
- Mascara links, e-mails, menções, CPF e telefones dentro do texto.
- Remove publicações vazias e repetidas.
- Grava um arquivo TSV em dados/ (na raiz do repositório), pronto para HDFS e Hive.

A pasta de trabalho (dados/, .env com o salt) é a raiz do repositório; para usar outra,
defina a variável de ambiente PIVB_PASTA.
"""
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

SERVIDOR = "https://bsky.social/xrpc/"
DIAS = 365
DIAS_JANELA = 30
MAX_PAGINAS = 10  # 100 publicações por página
PAUSA = 0.3
BRASILIA = timezone(timedelta(hours=-3))
PASTA = Path(os.environ.get("PIVB_PASTA") or Path(__file__).resolve().parent.parent)

# termo de busca -> assunto
TERMOS = {
    "remédio caro": "preco",
    "preço remédio": "preco",
    "farmácia cara": "preco",
    "preço farmácia": "preco",
    "remédio mais barato": "preco",
    "remédio genérico": "preco",
    "desconto farmácia": "preco",
    "comparar preço remédio": "preco",
    "pesquisar preço remédio": "preco",
    "falta remédio": "falta",
    "remédio em falta": "falta",
    "farmácia não tem": "falta",
    "atendimento farmácia": "atendimento",
    "demora farmácia": "atendimento",
    "fila farmácia": "atendimento",
    "entrega farmácia": "entrega",
    "farmácia perto": "proximidade_horario",
    "farmácia 24 horas": "proximidade_horario",
    "farmácia popular": "farmacia_popular",
    "drogaria": "geral",
}

COLUNAS = [
    "id", "autor", "data", "hora", "mes", "assuntos", "termos",
    "curtidas", "reposts", "respostas", "texto",
]

MASCARAS = [
    (re.compile(r"(https?://|www\.)\S+", re.I), "[link]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    # endereço sem http (ex.: site.com.br/pagina)
    (re.compile(r"\b(?:[\w-]+\.)+[a-z]{2,}/\S*", re.I), "[link]"),
    (re.compile(r"@[\w.-]+"), "[usuario]"),
    (re.compile(r"\b[\w-]+\.bsky\.social\b", re.I), "[usuario]"),
    (re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), "[numero]"),
    (re.compile(r"(?<!\d)(\+?55[\s.-]?)?\(?\d{2}\)?[\s.-]?9?\d{4}[\s.-]?\d{4}(?!\d)"), "[numero]"),
]


class Interrompida(Exception):
    """Muitas falhas seguidas: para a coleta e grava o que já veio."""


def chamar(metodo, parametros=None, corpo=None, token=None):
    url = SERVIDOR + metodo
    if parametros:
        url += "?" + urllib.parse.urlencode(parametros)
    cabecalhos = {"User-Agent": "pi-vb-coletor/1.0"}
    if token:
        cabecalhos["Authorization"] = "Bearer " + token
    dados = None
    if corpo is not None:
        dados = json.dumps(corpo).encode()
        cabecalhos["Content-Type"] = "application/json"
    pedido = urllib.request.Request(url, data=dados, headers=cabecalhos)
    for tentativa in range(1, 4):
        try:
            with urllib.request.urlopen(pedido, timeout=30) as resposta:
                return json.load(resposta)
        except urllib.error.HTTPError as erro:
            if tentativa == 3 or not (erro.code == 429 or erro.code >= 500):
                raise
            espera = 60 if erro.code == 429 else 5
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if tentativa == 3:
                raise
            espera = 5
        print(f"  servidor ocupado ou sem resposta, aguardando {espera} s...")
        time.sleep(espera)


def entrar():
    usuario = input("Usuário do Bluesky (ex.: nome.bsky.social): ").strip().lstrip("@")
    senha = getpass.getpass("Senha de APP (não aparece ao digitar): ").strip()
    if not re.fullmatch(r"[a-z0-9]{4}(-[a-z0-9]{4}){3}", senha):
        sys.exit(
            "Isso não parece uma senha de app (formato xxxx-xxxx-xxxx-xxxx).\n"
            "Não use a senha principal da conta."
        )
    try:
        sessao = chamar(
            "com.atproto.server.createSession",
            corpo={"identifier": usuario, "password": senha},
        )
    except urllib.error.HTTPError as erro:
        sys.exit(f"Não foi possível entrar (erro {erro.code}). Confira usuário e senha de app.")
    return sessao["accessJwt"]


def preparar_pasta():
    """Cria a pasta do projeto, o .gitignore e o salt (que nunca vai para o GitHub)."""
    (PASTA / "dados").mkdir(parents=True, exist_ok=True)
    gitignore = PASTA / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(".env\ndados/\n__pycache__/\n", encoding="utf-8")
    env = PASTA / ".env"
    if env.exists():
        for linha in env.read_text(encoding="utf-8").splitlines():
            if linha.startswith("PIVB_SALT="):
                salt = linha.split("=", 1)[1].strip()
                if salt:
                    return salt.encode()
    salt = secrets.token_hex(32)
    descritor = os.open(env, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(descritor, "a", encoding="utf-8") as arquivo:
        arquivo.write(f"\nPIVB_SALT={salt}\n")
    os.chmod(env, 0o600)
    return salt.encode()


def codigo(salt, valor):
    return hmac.new(salt, valor.encode(), hashlib.sha256).hexdigest()[:20]


def limpar(texto):
    for padrao, troca in MASCARAS:
        texto = padrao.sub(troca, texto)
    # split() remove tabulações, quebras de linha e espaços repetidos
    return " ".join(texto.replace("\x00", " ").split())


def ler_data(valor):
    try:
        data = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except ValueError:
        return None
    return data if data.tzinfo else data.replace(tzinfo=timezone.utc)


def formato_api(data):
    return data.strftime("%Y-%m-%dT%H:%M:%SZ")


def paginar(termo, inicio, fim, token):
    """Devolve (publicações, se a janela veio completa)."""
    publicacoes, cursor = [], None
    for numero in range(MAX_PAGINAS):
        parametros = {
            "q": termo, "lang": "pt", "sort": "latest", "limit": 100,
            "since": formato_api(inicio), "until": formato_api(fim),
        }
        if cursor:
            parametros["cursor"] = cursor
        try:
            pagina = chamar("app.bsky.feed.searchPosts", parametros, token=token)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if numero == 0:
                raise
            return publicacoes, False
        publicacoes.extend(pagina.get("posts", []))
        cursor = pagina.get("cursor")
        time.sleep(PAUSA)
        if not cursor:
            return publicacoes, True
    return publicacoes, False


def coletar(termo, inicio, fim, token, guardar, estado):
    try:
        publicacoes, completa = paginar(termo, inicio, fim, token)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as erro:
        estado["falhas"].append(f"{termo} {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}: {erro}")
        estado["seguidas"] += 1
        if estado["seguidas"] >= 5:
            raise Interrompida
        return
    estado["seguidas"] = 0
    guardar(termo, publicacoes)
    if completa:
        return
    if fim - inicio > timedelta(days=1):
        meio = inicio + (fim - inicio) / 2
        coletar(termo, inicio, meio, token, guardar, estado)
        coletar(termo, meio, fim, token, guardar, estado)
    else:
        estado["falhas"].append(f"{termo} {inicio:%d/%m/%Y}: dia com mais publicações que o limite")


def remover_repetidas(registros):
    """Mesmo autor repetindo o mesmo texto (propaganda, robôs): fica só a mais antiga.

    Os termos e assuntos da repetida são somados à que ficou. Devolve
    (lista de publicações únicas, quantidade de repetidas removidas).
    Rodar de novo sobre o resultado não muda nada (idempotente).
    """
    unicos, repetidas = {}, 0
    for registro in sorted(registros, key=lambda r: (r["data"], r["hora"], r["id"])):
        chave = (registro["autor"], registro["texto"].casefold())
        if chave in unicos:
            unicos[chave]["termos"] |= registro["termos"]
            unicos[chave]["assuntos"] |= registro["assuntos"]
            repetidas += 1
        else:
            unicos[chave] = registro
    return list(unicos.values()), repetidas


def main():
    token = entrar()
    salt = preparar_pasta()
    fim = datetime.now(timezone.utc)
    inicio = fim - timedelta(days=DIAS)
    registros, vazias = {}, set()

    def guardar(termo, publicacoes):
        for post in publicacoes:
            chave = codigo(salt, post["uri"])
            conteudo = post.get("record", {})
            texto = limpar(str(conteudo.get("text", "")))
            if not texto:
                vazias.add(chave)
                continue
            registro = registros.get(chave)
            if registro is None:
                data = ler_data(conteudo.get("createdAt"))
                folga = timedelta(days=2)
                if data is None or not (inicio - folga <= data <= fim + folga):
                    data = ler_data(post.get("indexedAt"))
                if data is None:
                    continue
                local = data.astimezone(BRASILIA)
                registro = registros[chave] = {
                    "id": chave,
                    "autor": codigo(salt, post.get("author", {}).get("did", "")),
                    "data": f"{local:%Y-%m-%d}",
                    "hora": local.hour,
                    "mes": f"{local:%Y-%m}",
                    "assuntos": set(),
                    "termos": set(),
                    "curtidas": int(post.get("likeCount", 0)),
                    "reposts": int(post.get("repostCount", 0)),
                    "respostas": int(post.get("replyCount", 0)),
                    "texto": texto,
                }
            registro["termos"].add(termo)
            registro["assuntos"].add(TERMOS[termo])

    estado = {"falhas": [], "seguidas": 0}
    interrompida = False
    print(f"\nColetando os últimos {DIAS} dias. Pode levar alguns minutos.\n")
    try:
        for numero, termo in enumerate(TERMOS, 1):
            antes = len(registros)
            comeco = inicio
            while comeco < fim:
                limite = min(comeco + timedelta(days=DIAS_JANELA), fim)
                coletar(termo, comeco, limite, token, guardar, estado)
                comeco = limite
            print(f"[{numero:>2}/{len(TERMOS)}] {termo:<24} +{len(registros) - antes} novas")
    except Interrompida:
        interrompida = True
        print("\nMuitas falhas seguidas: coleta interrompida.")

    finais, repetidas = remover_repetidas(registros.values())
    if not finais:
        sys.exit("Nada foi coletado; nenhum arquivo foi gravado.")

    sufixo = "_INCOMPLETA" if interrompida else ""
    destino = PASTA / "dados" / f"publicacoes_{datetime.now(BRASILIA):%Y%m%d_%H%M%S}{sufixo}.tsv"
    provisorio = destino.with_suffix(".parcial")
    with open(provisorio, "w", encoding="utf-8", newline="") as arquivo:
        arquivo.write("\t".join(COLUNAS) + "\n")
        for registro in finais:
            linha = dict(registro)
            linha["assuntos"] = "|".join(sorted(linha["assuntos"]))
            linha["termos"] = "|".join(sorted(linha["termos"]))
            arquivo.write("\t".join(str(linha[c]) for c in COLUNAS) + "\n")
    os.replace(provisorio, destino)

    print(f"\nPublicações gravadas: {len(finais)}")
    print(f"Autores diferentes:   {len({r['autor'] for r in finais})}")
    print(f"Removidas vazias:     {len(vazias)}")
    print(f"Removidas repetidas:  {repetidas}")
    print("\nPor assunto (uma publicação pode ter mais de um):")
    for assunto, total in Counter(a for r in finais for a in r["assuntos"]).most_common():
        print(f"  {assunto:<22}{total:>6}")
    print("\nPor mês:")
    for mes, total in sorted(Counter(r["mes"] for r in finais).items()):
        print(f"  {mes}  {total:>6}")
    if estado["falhas"]:
        print(f"\nAtenção, {len(estado['falhas'])} trecho(s) incompleto(s):")
        for falha in estado["falhas"][:10]:
            print("  " + falha)
    print(f"\nArquivo: {destino}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nInterrompido. Nenhum arquivo foi gravado.")
