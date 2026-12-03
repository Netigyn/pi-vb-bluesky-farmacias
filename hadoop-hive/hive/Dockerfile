FROM apache/hive:4.0.1
# Pasta do metastore (Derby) pertencente ao usuário "hive", para o volume nomeado ser gravável.
USER root
RUN mkdir -p /opt/hive/metastore && chown -R hive:hive /opt/hive/metastore
USER hive
