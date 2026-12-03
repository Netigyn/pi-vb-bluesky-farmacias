-- PI V-B: 5 consultas analíticas (HiveQL) + 1 extra.
-- Base: pi.publicacoes (publicações tratadas; assuntos e termos são listas).
-- Atenção: assuntos vêm de palavras-chave; os números são INDÍCIOS, não estatística.
USE pi;

-- C0. Resumo: quantas publicações tratadas há de cada tipo (relato, notícia/anúncio, política)
SELECT tipo, COUNT(*) AS publicacoes, COUNT(DISTINCT autor) AS autores
FROM publicacoes
GROUP BY tipo
ORDER BY publicacoes DESC;

-- C1. Assuntos mais frequentes (só relatos, sem notícia/anúncio e sem política)
SELECT assunto, COUNT(*) AS publicacoes, COUNT(DISTINCT autor) AS autores
FROM publicacoes LATERAL VIEW explode(assuntos) t AS assunto
WHERE tipo = 'relato'
GROUP BY assunto
ORDER BY publicacoes DESC;

-- C2. Evolução mensal de cada assunto
SELECT mes, assunto, COUNT(*) AS publicacoes
FROM publicacoes LATERAL VIEW explode(assuntos) t AS assunto
WHERE tipo = 'relato'
GROUP BY mes, assunto
ORDER BY mes, assunto;

-- C3. Publicações sobre preço: tom da fala (caro, barato, comparação), pelo texto
SELECT tom, COUNT(*) AS publicacoes
FROM (
  SELECT CASE
           WHEN texto RLIKE '(?i)\\b(caro|cara|caros|caras)\\b' AND texto RLIKE '(?i)\\b(barato|barata|baratos|baratas)\\b' THEN 'caro e barato juntos'
           WHEN texto RLIKE '(?i)compar|pesquis'                 THEN 'compara ou pesquisa preço'
           WHEN texto RLIKE '(?i)\\b(caro|cara|caros|caras)\\b'    THEN 'caro'
           WHEN texto RLIKE '(?i)\\b(barato|barata|baratos|baratas)\\b' THEN 'barato'
           ELSE 'outros termos de preço'
         END AS tom
  FROM publicacoes
  WHERE tipo = 'relato' AND array_contains(assuntos, 'preco')
) x
GROUP BY tom
ORDER BY publicacoes DESC;

-- C4. Medicamentos mais citados nas publicações de preço ou falta (dicionário em pi.medicamentos)
SELECT m.nome AS medicamento, COUNT(*) AS publicacoes
FROM publicacoes p CROSS JOIN medicamentos m
WHERE p.tipo = 'relato'
  AND (array_contains(p.assuntos, 'preco') OR array_contains(p.assuntos, 'falta'))
  AND lower(p.texto) LIKE concat('%', m.nome, '%')
GROUP BY m.nome
ORDER BY publicacoes DESC
LIMIT 10;

-- C5. Reclamação x dúvida x elogio por assunto (por palavras-chave: aproximado)
SELECT assunto,
       CASE
         WHEN texto RLIKE '(?i)\\?'                                  THEN 'duvida'
         WHEN texto RLIKE '(?i)(obrigad|ótimo|otimo|excelente|bom atendimento|recomendo)' THEN 'elogio'
         ELSE 'reclamacao_ou_relato'
       END AS tipo_de_fala,
       COUNT(*) AS publicacoes
FROM publicacoes LATERAL VIEW explode(assuntos) t AS assunto
WHERE tipo = 'relato'
GROUP BY assunto,
       CASE
         WHEN texto RLIKE '(?i)\\?'                                  THEN 'duvida'
         WHEN texto RLIKE '(?i)(obrigad|ótimo|otimo|excelente|bom atendimento|recomendo)' THEN 'elogio'
         ELSE 'reclamacao_ou_relato'
       END
ORDER BY assunto, publicacoes DESC;

-- C6 (extra). Horários de pico das publicações
SELECT hora, COUNT(*) AS publicacoes
FROM publicacoes
WHERE tipo = 'relato'
GROUP BY hora
ORDER BY hora;

-- C7 (extra). Farmácia Popular por mês e tipo (inclui política: contexto do debate eleitoral de outubro)
SELECT mes, tipo, COUNT(*) AS publicacoes
FROM publicacoes
WHERE array_contains(assuntos, 'farmacia_popular')
GROUP BY mes, tipo
ORDER BY mes, tipo;
