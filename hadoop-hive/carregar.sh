#!/bin/bash
# Copia os dois TSV para o HDFS (um por pasta) e cria as tabelas no Hive.
set -euo pipefail
cd "$(dirname "$0")"

echo "Arquivos em dados/:"; docker compose exec -T namenode bash -c 'ls -l /dados'
docker compose exec -T namenode bash -c '
  set -e
  B=$(ls -1 /dados/publicacoes_*.tsv | tail -1)
  T=$(ls -1 /dados/tratadas_*.tsv | tail -1)
  echo "Bruto:   $B"; echo "Tratado: $T"
  hdfs dfs -mkdir -p /pi/bruto /pi/tratado /user/hive/warehouse /tmp
  hdfs dfs -chmod -R 777 /user/hive /tmp /pi
  hdfs dfs -rm -f /pi/bruto/* /pi/tratado/* >/dev/null 2>&1 || true
  hdfs dfs -put -f "$B" /pi/bruto/
  hdfs dfs -put -f "$T" /pi/tratado/
  hdfs dfs -ls -h /pi/bruto /pi/tratado
'
echo "Criando tabelas no Hive (pode levar 1 a 2 minutos)..."
docker compose exec -T hive beeline -u "jdbc:hive2://localhost:10000/" -n hive --silent=true -f /sql/01_tabelas.sql
docker compose exec -T hive beeline -u "jdbc:hive2://localhost:10000/" -n hive --silent=true --outputformat=table -f /sql/02_conferencia.sql
