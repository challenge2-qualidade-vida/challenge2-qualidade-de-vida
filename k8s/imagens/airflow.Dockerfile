# Imagem do Airflow da produção (#179): a imagem oficial com as DAGs do projeto.
# Montada no servidor e importada no containerd do k3s, como as outras (scripts/servidor/airflow.sh).
# A imagem completa (e não a "slim") já traz o driver do PostgreSQL usado pelo banco de metadados.
FROM apache/airflow:3.4.0-python3.12

COPY --chown=airflow:root dags/ /opt/airflow/dags/
