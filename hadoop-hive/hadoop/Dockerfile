FROM apache/hadoop:3.3.6
# Pastas de dados do HDFS pertencentes ao usuário "hadoop", para os volumes nomeados serem graváveis.
USER root
RUN mkdir -p /hadoop/dfs/name /hadoop/dfs/data && chown -R hadoop:hadoop /hadoop
USER hadoop
