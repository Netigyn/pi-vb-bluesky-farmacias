# O que se fala no Bluesky sobre preço e falta de remédio

Projeto Integrador V-B (Tecnólogo em IA e Big Data, PUC Goiás, EAD) — professor Thalles Bruno Gonçalves Nery dos Santos.
Autor: Giancarlo Neves da Cruz.

O projeto coleta publicações públicas em português do Bluesky sobre farmácias e remédios,
trata os dados no **HDFS**, consulta com **HiveQL** no **Hive** e mostra os totais em um
painel **Streamlit**. A pergunta é: *o que as pessoas dizem sobre preço, falta de remédio e
atendimento de farmácia, e o que isso indica para um aplicativo que mostra o remédio mais
barato num raio de 5 km?*

A organização parceira é o BuscaDrogaria (aplicativo de comparação de preços de medicamentos
em Goiânia e Aparecida de Goiânia), que aqui aparece só como o caso de uso do estudo.

> **Os números são indícios, não estatística.** As publicações vêm de uma rede social,
> o assunto é identificado por palavras-chave e não sabemos onde os autores moram.

## Arquitetura

```
Bluesky (API oficial de busca)
        │  coleta/coletor.py   → pseudonimiza autores, mascara dados pessoais, remove repetidas
        ▼
dados/publicacoes_*.tsv  (bruto, só na máquina local)
        │  coleta/filtrar.py   → mantém só o que fala do tema e marca o tipo
        ▼
dados/tratadas_*.tsv
        │  hadoop-hive/carregar.sh
        ▼
HDFS  /pi/bruto  e  /pi/tratado
        │  hadoop-hive/sql/01_tabelas.sql  (tabelas externas + tabelas ORC)
        ▼
Hive  (banco "pi")  ──  sql/03_consultas.sql (consultas HiveQL)
        │  hadoop-hive/exportar_csv.sh  → só totais agregados
        ▼
resultados/csv/*.csv
        │
        ▼
dashboard/app.py  (Streamlit)
```

As camadas seguem o modelo medalhão (bronze, prata e ouro): o bruto (`/pi/bruto`) corresponde à bronze, o tratado (`/pi/tratado` e as tabelas ORC) à prata, e as consultas C0 a C7 (CSV de totais) à ouro.

## Estrutura do repositório

- `coleta/coletor.py`: coleta pela API oficial do Bluesky, com senha de app digitada no terminal.
- `coleta/filtrar.py`: tratamento; separa as publicações que falam do tema e marca o tipo
  (`relato`, `noticia_anuncio` ou `politica`).
- `hadoop-hive/`: HDFS (namenode e datanode) e HiveServer2 em Docker Compose, scripts de carga e exportação
  e os arquivos HiveQL em `sql/`.
- `dashboard/`: painel Streamlit (lê só os CSV de totais).
- `tests/`: testes das regras de privacidade e de classificação (só frases inventadas).
- Ficam fora do repositório (`.gitignore`): `.env`, `dados/` e `resultados/`.

## Requisitos

Todas as ferramentas são gratuitas e de código aberto.

- Linux (testado no Linux Mint 22), Python 3.11 ou mais novo.
- Docker e Docker Compose. A pilha HDFS + Hive usa cerca de 4 GB de memória.
- Uma conta no Bluesky e uma **senha de app** (Configurações → Senhas de app). Nunca use a senha principal.

## Passo a passo

Todos os comandos partem da raiz do repositório.

**1. Coletar.** O script pede o usuário e a senha de app no terminal; a senha não é gravada em lugar nenhum.
Na primeira execução ele cria `.env` com um salt aleatório (`PIVB_SALT`), usado para pseudonimizar os autores.
Guarde esse arquivo: sem o mesmo salt, os códigos dos autores mudam.

```bash
python3 coleta/coletor.py
```

Resultado: `dados/publicacoes_AAAAMMDD_HHMMSS.tsv`. Para usar outra pasta de trabalho, defina `PIVB_PASTA`.

**2. Tratar.**

```bash
python3 coleta/filtrar.py
```

Resultado: `dados/tratadas_AAAAMMDD_HHMMSS.tsv`. O arquivo bruto não é alterado.

**3. Subir HDFS e Hive.**

```bash
cd hadoop-hive
docker compose up -d
# espera o Hive aceitar conexões (no máximo uns 3 minutos)
for i in $(seq 1 40); do
  docker compose exec -T hive beeline -u "jdbc:hive2://localhost:10000/" -n hive -e "select 1" >/dev/null 2>&1 && break
  sleep 5
done
```

Por padrão o Compose lê os TSV de `../dados`; para outra pasta, defina `DADOS_DIR` antes do `up`.

**4. Carregar no HDFS e criar as tabelas.**

```bash
./carregar.sh
```

O script copia os dois arquivos para `/pi/bruto` e `/pi/tratado` e executa `sql/01_tabelas.sql` e `sql/02_conferencia.sql`
(a conferência mostra as contagens de linhas e de autores de cada tabela).

**5. Exportar os totais das consultas.**

```bash
./exportar_csv.sh                      # todas as consultas
./exportar_csv.sh ../resultados/csv 7  # só a consulta C7
```

**6. Abrir o painel.**

```bash
cd ..
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run dashboard/app.py
```

Abra http://127.0.0.1:8501. Se o Chrome oferecer traduzir a página, escolha "mostrar original": a tradução
automática altera os textos do painel. Outra pasta de CSV pode ser indicada em `PIVB_CSV`.

**7. Desligar.**

```bash
cd hadoop-hive
docker compose down
```

Use `down` e **não** `docker compose stop` seguido de `up`: o HiveServer2 pode não subir de novo
("HiveServer2 running as process ..."). **Não use `down -v` enquanto quiser manter os dados**,
porque `-v` apaga os volumes do HDFS e do Hive. Para apagar tudo ao terminar o projeto, aí sim, use `docker compose down -v`.

## Consultas HiveQL (`hadoop-hive/sql/03_consultas.sql`)

Base: `pi.publicacoes` (ORC, `assuntos` e `termos` como listas, `dia` como `DATE`).

- **C0**: quantas publicações há de cada tipo (relato, notícia/anúncio, política).
- **C1**: assuntos mais frequentes entre os relatos.
- **C2**: evolução mensal de cada assunto.
- **C3**: tom das publicações sobre preço (caro, barato, comparação).
- **C4**: medicamentos mais citados em publicações de preço ou falta (dicionário pequeno em `pi.medicamentos`).
- **C5**: relato ou reclamação, dúvida e elogio por assunto.
- **C6**: horários de maior volume de publicações.
- **C7**: Farmácia Popular por mês e tipo, para contextualizar o pico de outubro de 2026.

Assuntos: `preco`, `falta`, `atendimento`, `entrega`, `proximidade_horario` e `farmacia_popular`.
Uma publicação pode ter mais de um assunto.

## Testes

```bash
python3 -m unittest discover -s tests -v
```

Os testes cobrem as máscaras de privacidade, o código pseudonimizado dos autores, a classificação de assunto e tipo
e a remoção de publicações repetidas (inclusive rodar duas vezes e obter o mesmo resultado). São frases inventadas, sem dado real.

## Qualidade e governança

**Responsável e finalidade.** Giancarlo Neves da Cruz é o responsável pelos dados. A finalidade é acadêmica
(Projeto Integrador V-B, PUC Goiás): estudar o que se diz no Bluesky sobre preço e falta de remédio, tendo o
BuscaDrogaria como caso de uso. Os dados não são usados para outra finalidade nem para identificar pessoas.

**Origem do dado.** Todos os dados são reais e públicos, vindos da API oficial de busca do Bluesky.
Não há dados de demonstração nem sintéticos neste projeto, então não existe mistura entre os dois.

**Regras de descarte, na ordem em que acontecem** (cada publicação cai no primeiro motivo que se aplica):

1. *Vazia* (`coletor.py`): texto em branco depois de mascarar links e dados pessoais.
2. *Sem data válida* (`coletor.py`): `createdAt` ausente ou fora de ±2 dias da janela; nesse caso usa-se `indexedAt`, e sem nenhuma das duas a publicação é descartada.
3. *Repetida* (`coletor.py`): a mesma publicação achada por mais de uma busca conta uma vez (a chave é o código da URI); e o mesmo autor com o mesmo texto também conta uma vez, e fica a mais antiga.
4. *Fora do tema* (`filtrar.py`): nenhum sinal de assunto perto de uma palavra de remédio ou farmácia.

A identidade da publicação é um código HMAC-SHA256 da URI com salt secreto, então ela não revela o autor e
serve de chave estável.

**Aproveitamento da coleta de 30/11/2026.** A busca encontrou 4.691 publicações: 13 vazias e 359 repetidas
foram removidas (restaram 4.319 no arquivo bruto) e o filtro por tema mantém 2.572 (55% do que foi
encontrado); 1.747 ficam de fora por não falarem do tema. Os dois scripts imprimem esses contadores ao
terminar; se o aproveitamento cair muito numa nova coleta, vale investigar antes de usar os números.

**Reprocessamento.** O arquivo bruto nunca é alterado: `filtrar.py` sempre lê o bruto mais recente e grava um
`tratadas_*.tsv` novo. As tabelas do Hive são apagadas e recriadas a cada `carregar.sh`, então repetir o
passo a passo dá o mesmo resultado (o `carregar.sh` também troca os arquivos que já estavam no HDFS).

**Acesso.** O dado bruto (com texto das publicações) fica só na máquina local, em `dados/`. O painel lê apenas
CSV de totais, sem publicação, autor ou posição individual. O HDFS e o Hive rodam em Docker, só na máquina local.

## Privacidade e LGPD

Cuidados adotados (não substituem parecer jurídico):

- **Autores pseudonimizados.** Nome, usuário, DID e endereço da publicação não são gravados. O autor vira
  um código HMAC-SHA256 com salt secreto, e o salt fica só no `.env` (fora do GitHub).
- **Texto mascarado.** Links (com ou sem `http`), e-mails, menções, domínios `.bsky.social`, CPF e telefones
  são trocados por marcas como `[link]` e `[usuario]`.
- **Só dados públicos, pela API oficial**, com senha de app e sem tentar identificar ninguém nem descobrir localização.
- **Minimização e agregação.** O painel e o repositório mostram só totais. Nenhuma publicação individual,
  autor ou posição de pessoa é exibida.
- **Dados sensíveis.** Saúde e opinião política são dados pessoais sensíveis na LGPD (Lei 13.709/2018, art. 5º, II).
  Por isso medicamentos aparecem só como contagem, e a política só como total por mês.
- **Dados fora do repositório.** `dados/`, `resultados/` e `.env` estão no `.gitignore`.

## Limitações

- Amostra de uma rede social, sem localização dos autores: não representa a população nem permite projeção.
- A seleção por palavras-chave deixa ruído (notícias, anúncios, piadas) e perde publicações que usam outras palavras.
- Poucas menções por medicamento: a C4 serve como pista, não como ranking.
- A divisão entre relato, dúvida e elogio (C5) é aproximada.
- Os textos explicativos das seções 2 e 7 do painel descrevem a coleta de 30/11/2026; com outra coleta, os números mudam
  e esses textos precisam ser revistos.

## Coleta usada no relatório (30/11/2026)

4.319 publicações brutas de 2.400 autores, dos últimos 365 dias, depois de remover 359 repetidas e 13 vazias.
O filtro manteve 2.572 publicações (1.747 descartadas). Em outubro de 2026 o assunto Farmácia Popular teve um
pico ligado ao debate eleitoral do segundo turno, por isso o painel separa esse contexto na seção 7 e as
recomendações usam só relatos.

## Referências e licença

Este projeto foi escrito sem copiar código do repositório de exemplo do professor
([thallesbruno/bluesky-analytics](https://github.com/thallesbruno/bluesky-analytics)), que serviu de referência de escopo.
Licença MIT (veja `LICENSE`).
