USE pi;
SELECT 'bruto_ext' AS tabela, COUNT(*) AS linhas, COUNT(DISTINCT autor) AS autores FROM bruto_ext
UNION ALL
SELECT 'tratado_ext', COUNT(*), COUNT(DISTINCT autor) FROM tratado_ext
UNION ALL
SELECT 'publicacoes', COUNT(*), COUNT(DISTINCT autor) FROM publicacoes;
