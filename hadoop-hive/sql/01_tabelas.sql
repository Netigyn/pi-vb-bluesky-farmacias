-- PI V-B: tabelas do Hive sobre os arquivos que estão no HDFS.
-- Camada 1 (externas): leem direto os TSV de /pi/bruto e /pi/tratado.
-- Camada 2 (ORC, tipadas): data como DATE, assuntos e termos como lista.

CREATE DATABASE IF NOT EXISTS pi;
USE pi;

DROP TABLE IF EXISTS bruto_ext;
CREATE EXTERNAL TABLE bruto_ext (
  id STRING, autor STRING, `data` STRING, hora INT, mes STRING,
  assuntos STRING, termos STRING, curtidas INT, reposts INT, respostas INT,
  texto STRING
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' LINES TERMINATED BY '\n'
STORED AS TEXTFILE
LOCATION '/pi/bruto'
TBLPROPERTIES ('skip.header.line.count'='1');

DROP TABLE IF EXISTS tratado_ext;
CREATE EXTERNAL TABLE tratado_ext (
  id STRING, autor STRING, `data` STRING, hora INT, mes STRING,
  assuntos STRING, termos STRING, curtidas INT, reposts INT, respostas INT,
  texto STRING, tipo STRING
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' LINES TERMINATED BY '\n'
STORED AS TEXTFILE
LOCATION '/pi/tratado'
TBLPROPERTIES ('skip.header.line.count'='1');

DROP TABLE IF EXISTS publicacoes;
CREATE TABLE publicacoes STORED AS ORC AS
SELECT id, autor,
       CAST(`data` AS DATE)               AS dia,
       hora, mes,
       split(assuntos, '\\|')             AS assuntos,
       IF(termos = '', array(), split(termos, '\\|')) AS termos,
       curtidas, reposts, respostas, texto, tipo
FROM tratado_ext;

DROP TABLE IF EXISTS publicacoes_brutas;
CREATE TABLE publicacoes_brutas STORED AS ORC AS
SELECT id, autor, CAST(`data` AS DATE) AS dia, hora, mes,
       split(assuntos, '\\|') AS assuntos,
       curtidas, reposts, respostas
FROM bruto_ext;

-- Dicionário de medicamentos usado na consulta C4 (lista pequena, conferida à mão).
DROP TABLE IF EXISTS medicamentos;
CREATE TABLE medicamentos (nome STRING) STORED AS TEXTFILE;
INSERT INTO medicamentos VALUES
 ('dipirona'),('paracetamol'),('ibuprofeno'),('diclofenaco'),('nimesulida'),('dorflex'),
 ('neosaldina'),('buscopan'),('amoxicilina'),('azitromicina'),('cefalexina'),('omeprazol'),
 ('losartana'),('atenolol'),('enalapril'),('captopril'),('sinvastatina'),('hidroclorotiazida'),
 ('metformina'),('insulina'),('ozempic'),('mounjaro'),('levotiroxina'),('puran'),
 ('fluoxetina'),('sertralina'),('rivotril'),('clonazepam'),('ritalina'),('anticoncepcional'),
 ('loratadina'),('dexametasona'),('prednisona'),('vitamina d'),('colagenos'),('tadalafila');
