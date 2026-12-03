"""PI V-B - Painel: o que se fala no Bluesky sobre preço e falta de remédios.

Lê os CSV exportados do Hive (hadoop-hive/exportar_csv.sh). Mostra só totais
agregados: nenhuma publicação individual aparece aqui (LGPD).

Uso:  streamlit run dashboard/app.py
Pasta dos CSV: variável PIVB_CSV ou, por padrão, resultados/csv na raiz do repositório
"""
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

PASTA = Path(os.environ.get("PIVB_CSV") or Path(__file__).resolve().parent.parent / "resultados" / "csv")

ASSUNTO = {
    "preco": "Preço",
    "falta": "Falta de remédio",
    "atendimento": "Atendimento",
    "entrega": "Entrega",
    "proximidade_horario": "Proximidade e horário",
    "farmacia_popular": "Farmácia Popular",
}
FALA = {
    "reclamacao_ou_relato": "Relato ou reclamação",
    "duvida": "Dúvida",
    "elogio": "Elogio",
}
TIPO = {"relato": "Relato", "noticia_anuncio": "Notícia ou anúncio", "politica": "Política"}
MES_PARCIAL = "2025-11"  # a coleta começou no último dia desse mês

st.set_page_config(page_title="PI V-B - Bluesky e farmácias", layout="wide")


def mostrar(grafico):
    """Compatível com versões novas e antigas do Streamlit."""
    try:
        st.altair_chart(grafico, width="stretch")
    except TypeError:
        st.altair_chart(grafico, use_container_width=True)


@st.cache_data
def _ler(caminho, modificado):
    """O horário de modificação entra na chave: se os CSV forem exportados de novo, o painel atualiza."""
    df = pd.read_csv(caminho)
    df.columns = [c.split(".")[-1] for c in df.columns]
    return df


def ler(nome):
    caminho = PASTA / f"{nome}.csv"
    if not caminho.exists():
        return None
    return _ler(str(caminho), caminho.stat().st_mtime)


dados = {n: ler(n) for n in ["c0_tipos", "c1_assuntos", "c2_mensal", "c3_tom_preco",
                             "c4_medicamentos", "c5_tipo_fala", "c6_horas"]}
faltando = [n for n, d in dados.items() if d is None]
if faltando:
    st.error(f"Não encontrei estes arquivos em {PASTA}: {', '.join(faltando)}.")
    st.info("Rode antes:  cd hadoop-hive && ./exportar_csv.sh")
    st.stop()

c0, c1, c2, c3, c4, c5, c6 = (dados[n] for n in
                              ["c0_tipos", "c1_assuntos", "c2_mensal", "c3_tom_preco",
                               "c4_medicamentos", "c5_tipo_fala", "c6_horas"])
c7 = ler("c7_farmacia_popular")  # opcional: contexto do debate eleitoral
c1["assunto"] = c1["assunto"].map(ASSUNTO)
c2["assunto"] = c2["assunto"].map(ASSUNTO)
c5["assunto"] = c5["assunto"].map(ASSUNTO)
c5["tipo_de_fala"] = c5["tipo_de_fala"].map(FALA)

st.title("O que se fala no Bluesky sobre preço e falta de remédios")
st.caption(
    "Publicações públicas do Bluesky dos últimos 12 meses (até 30/11/2026), tratadas no HDFS e "
    "consultadas com HiveQL. Os números são **indícios** a partir de palavras-chave: "
    "não representam a população nem permitem projeção. Não sabemos onde moram os autores."
)

# ---------------------------------------------------------------- indicadores
total = int(c0["publicacoes"].sum())
relatos = int(c0.loc[c0["tipo"] == "relato", "publicacoes"].sum())
n_preco = int(c1.loc[c1["assunto"] == "Preço", "publicacoes"].sum())
n_falta = int(c1.loc[c1["assunto"] == "Falta de remédio", "publicacoes"].sum())
k1, k2, k3, k4 = st.columns(4)
k1.metric("Publicações tratadas", f"{total:,}".replace(",", "."))
k2.metric("Relatos (sem notícia, anúncio e política)", f"{relatos:,}".replace(",", "."))
k3.metric("Relatos sobre preço", f"{n_preco:,}".replace(",", "."))
k4.metric("Relatos sobre falta de remédio", f"{n_falta:,}".replace(",", "."))
st.caption("Uma publicação pode ter mais de um assunto, por isso a soma por assunto passa do total.")

# ---------------------------------------------------------------- 1 assuntos
st.header("1. Assuntos mais frequentes")
g = (alt.Chart(c1).mark_bar()
     .encode(x=alt.X("publicacoes:Q", title="Publicações"),
             y=alt.Y("assunto:N", sort="-x", title=None),
             tooltip=["assunto", "publicacoes", "autores"]))
mostrar(g)

# ---------------------------------------------------------------- 2 evolução
st.header("2. Evolução mês a mês")
mensal = c2[c2["mes"] != MES_PARCIAL]
escolha = st.multiselect("Assuntos", sorted(mensal["assunto"].unique()),
                         default=sorted(mensal["assunto"].unique()))
g = (alt.Chart(mensal[mensal["assunto"].isin(escolha)])
     .mark_line(point=True)
     .encode(x=alt.X("mes:O", title="Mês"),
             y=alt.Y("publicacoes:Q", title="Publicações"),
             color=alt.Color("assunto:N", title="Assunto"),
             tooltip=["mes", "assunto", "publicacoes"]))
mostrar(g)
st.caption(
    f"O mês {MES_PARCIAL} fica de fora porque a coleta começou só no último dia dele. "
    "O pico de Farmácia Popular em outubro (quase metade entre os dias 6 e 10) foi conferido "
    "por contagem de palavras: aparecem termos típicos de debate eleitoral sobre programas "
    "sociais, por isso ele não deve ser lido como aumento de demanda por remédio. "
    "Em outubro, 13 dos 78 relatos de preço também têm esses termos (contexto na seção 7)."
)

# ---------------------------------------------------------------- 3 preço
st.header("3. Como as pessoas falam de preço")
c3 = c3.copy()
c3["parte"] = c3["publicacoes"] / c3["publicacoes"].sum()
g = (alt.Chart(c3).mark_bar()
     .encode(x=alt.X("publicacoes:Q", title="Publicações sobre preço"),
             y=alt.Y("tom:N", sort="-x", title=None),
             tooltip=["tom", "publicacoes", alt.Tooltip("parte:Q", format=".0%", title="Parte")]))
mostrar(g)
st.caption("O tom vem de palavras como caro, barato, comparar. Muitas publicações falam de preço sem essas palavras.")

# ---------------------------------------------------------------- 4 remédios
st.header("4. Medicamentos citados em publicações de preço ou falta")
g = (alt.Chart(c4).mark_bar()
     .encode(x=alt.X("publicacoes:Q", title="Publicações"),
             y=alt.Y("medicamento:N", sort="-x", title=None),
             tooltip=["medicamento", "publicacoes"]))
mostrar(g)
st.caption("Poucas menções por medicamento (lista de nomes pequena e conferida à mão): serve como pista, não como ranking.")

# ---------------------------------------------------------------- 5 tipo de fala
st.header("5. Relato ou reclamação, dúvida e elogio")
g = (alt.Chart(c5).mark_bar()
     .encode(y=alt.Y("assunto:N", title=None),
             x=alt.X("publicacoes:Q", stack="normalize", title="Parte das publicações",
                     axis=alt.Axis(format="%")),
             color=alt.Color("tipo_de_fala:N", title="Tipo de fala"),
             tooltip=["assunto", "tipo_de_fala", "publicacoes"]))
mostrar(g)
st.caption("Dúvida = publicação com interrogação. Elogio = palavras como obrigado ou ótimo. "
           "O resto cai em relato ou reclamação. Classificação aproximada, por palavras-chave.")

# ---------------------------------------------------------------- 6 horários
st.header("6. Horários com mais publicações")
g = (alt.Chart(c6).mark_bar()
     .encode(x=alt.X("hora:O", title="Hora do dia (Brasília)"),
             y=alt.Y("publicacoes:Q", title="Publicações"),
             tooltip=["hora", "publicacoes"]))
mostrar(g)

# ---------------------------------------------------------------- 7 contexto político
st.header("7. Contexto: Farmácia Popular e o debate eleitoral de outubro")
if c7 is None:
    st.info("Para ver esta seção, rode:  cd hadoop-hive && ./exportar_csv.sh ../resultados/csv 7")
else:
    c7 = c7[c7["mes"] != MES_PARCIAL].copy()
    c7["tipo"] = c7["tipo"].map(TIPO)
    g = (alt.Chart(c7).mark_bar()
         .encode(x=alt.X("mes:O", title="Mês"),
                 y=alt.Y("publicacoes:Q", title="Publicações sobre Farmácia Popular"),
                 color=alt.Color("tipo:N", title="Tipo",
                                 scale=alt.Scale(domain=["Relato", "Notícia ou anúncio", "Política"],
                                                 range=["#0068c9", "#83c9ff", "#f59e0b"])),
                 tooltip=["mes", "tipo", "publicacoes"]))
    mostrar(g)
    pol_out = int(c7[(c7["mes"] == "2026-10") & (c7["tipo"] == "Política")]["publicacoes"].sum())
    rel_out = int(c7[(c7["mes"] == "2026-10") & (c7["tipo"] == "Relato")]["publicacoes"].sum())
    st.markdown(
        f"""
Em outubro de 2026 o assunto saiu do dia a dia e entrou na disputa presidencial: foram
{pol_out} publicações classificadas como política e {rel_out} relatos, contra poucas dezenas
nos meses vizinhos. Quase metade dos relatos cai entre os dias 6 e 10 de outubro, entre o primeiro e o
segundo turno (25/10), e eles trazem palavras como cortar, orçamento, aposentadoria e Bolsa Família.

**O que aconteceu no período, segundo a imprensa:** a campanha do presidente Lula alertou para o risco
de cortes em programas sociais, entre eles o Farmácia Popular, ligando o assunto à proposta de
ajuste nas contas públicas do candidato Flávio Bolsonaro. Em 9/10, Flávio Bolsonaro disse que
manteria e ampliaria o programa. Uma frase que circulava nas redes, atribuída a ele, anunciando o
fim do programa, foi classificada como falsa por uma checagem de fatos.
Este painel não avalia quem tem razão: mostra só que o tema ganhou volume por causa da campanha.
"""
    )
    st.caption(
        "Leitura do período feita a partir de reportagens (fontes abaixo); os totais vêm das publicações do Bluesky. "
        "Opinião política é dado pessoal sensível na LGPD: por isso só aparecem totais por mês, "
        "nunca publicações, autores ou posições de pessoas."
    )
    st.markdown(
        "Fontes: [Aos Fatos, checagem sobre a frase atribuída ao candidato]"
        "(https://www.aosfatos.org/noticias/flavio-bolsonaro-farmacia-popular/) · "
        "[Agência Brasil, via Acessa.com, 9/10/2026]"
        "(https://www.acessa.com/politica/2026/10/341994-flavio-bolsonaro-diz-que-vai-manter-bolsa-familia-e-farmacia-popular.html) · "
        "[Viva, 23/10/2026, o que estava em disputa no 2º turno]"
        "(https://viva.com.br/politica/a-farmacia-popular-vai-acabar-entenda-o-que-esta-em-disputa-no-2-turno.html)"
    )

# ---------------------------------------------------------------- recomendações
st.header("Recomendações para o BuscaDrogaria")
meses_preco = mensal[mensal["assunto"] == "Preço"]["publicacoes"]
duv_preco = int(c5[(c5["assunto"] == "Preço") & (c5["tipo_de_fala"] == "Dúvida")]["publicacoes"].sum())
horas_top = c6.sort_values("publicacoes", ascending=False).head(4)["hora"].sort_values().tolist()
meses_falta = mensal[mensal["assunto"] == "Falta de remédio"]["publicacoes"]

n_meses = mensal["mes"].nunique()
st.markdown(
    f"""
- **Dar destaque à comparação de preço.** Preço apareceu em {len(meses_preco)} dos {n_meses} meses
  analisados, entre {meses_preco.min()} e {meses_preco.max()} publicações por mês
  (média de {meses_preco.mean():.0f}). A queixa com preço é recorrente, não pontual.
- **Deixar claro que o aplicativo ajuda a achar o remédio mais barato.** {duv_preco} publicações
  sobre preço são perguntas, o que pode indicar gente procurando onde pagar menos.
- **Tratar a falta de remédio como segundo foco.** Foram {n_falta} relatos, entre {meses_falta.min()}
  e {meses_falta.max()} por mês. A pergunta "onde encontrar" merece espaço no aplicativo.
- **Priorizar a divulgação nos horários de maior movimento.** As horas com mais publicações foram
  {", ".join(f"{h}h" for h in horas_top)}.
- **Cuidado ao usar estes números.** São indícios de uma amostra de uma rede social e
  não dizem onde as pessoas moram nem como é o mercado. O ideal é confirmar com
  clientes e farmácias antes de decidir.
"""
)
st.caption("Fonte: Bluesky (API de busca pública). Tratamento: Python, HDFS e Hive. "
           "Nenhuma publicação individual é exibida; só totais.")
