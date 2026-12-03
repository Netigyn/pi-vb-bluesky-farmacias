#!/bin/bash
# Roda cada consulta de sql/03_consultas.sql no Hive e grava o resultado em um CSV.
# O painel (dashboard/app.py) lê esses CSV.
# Uso: ./exportar_csv.sh [pasta_de_saida] [numero_de_uma_consulta]   (ex.: ./exportar_csv.sh ../resultados/csv 7)
set -euo pipefail
cd "$(dirname "$0")"

SAIDA="${1:-../resultados/csv}"
SO="${2:-}"
mkdir -p "$SAIDA"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Separa o arquivo em um bloco por consulta (marcadores "-- C0.", "-- C1." ...),
# sem as linhas de comentário e sem linhas em branco.
awk -v d="$TMP" '
  /^-- C[0-9]/ { out = d "/c" substr($2, 2, 1) ".sql"; next }
  /^--/ || /^[[:space:]]*$/ { next }
  /^USE / { next }
  out != "" { print > out }
' sql/03_consultas.sql

nome() {
  case "$1" in
    0) echo "c0_tipos" ;;       1) echo "c1_assuntos" ;;
    2) echo "c2_mensal" ;;      3) echo "c3_tom_preco" ;;
    4) echo "c4_medicamentos" ;; 5) echo "c5_tipo_fala" ;;
    6) echo "c6_horas" ;;       7) echo "c7_farmacia_popular" ;;
    *) echo "c$1" ;;
  esac
}

for arq in $(ls "$TMP"/c*.sql | sort); do
  n="$(basename "$arq" .sql)"; n="${n#c}"
  if [ -n "$SO" ] && [ "$n" != "$SO" ]; then continue; fi
  destino="$SAIDA/$(nome "$n").csv"
  echo "Consulta C$n -> $destino"
  docker compose exec -T hive beeline -u "jdbc:hive2://localhost:10000/" -n hive \
    --silent=true --outputformat=csv2 \
    -e "USE pi; SET hive.resultset.use.unique.column.names=false; $(cat "$arq")" \
    2>"$TMP/aviso_$n.txt" | grep -v '^$' > "$destino.tmp"
  if [ ! -s "$destino.tmp" ] || grep -qiE "error|exception" "$TMP/aviso_$n.txt"; then
    echo "ERRO na consulta C$n:"; grep -iE "error|exception" "$TMP/aviso_$n.txt" | head -3 || true
    rm -f "$destino.tmp"; exit 1
  fi
  mv "$destino.tmp" "$destino"
  echo "   $(($(wc -l < "$destino") - 1)) linhas"
done
echo "Pronto. CSV em: $(cd "$SAIDA" && pwd)"
