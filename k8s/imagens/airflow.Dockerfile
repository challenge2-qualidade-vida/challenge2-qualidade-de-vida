# Imagem do Airflow da produção (#179): a imagem oficial com as DAGs do projeto.
# Montada no servidor e importada no containerd do k3s, como as outras (scripts/servidor/airflow.sh).
# A imagem completa (e não a "slim") já traz o driver do PostgreSQL usado pelo banco de metadados.
FROM apache/airflow:3.4.0-python3.12

# as tarefas só põem as etapas na fila do worker-retreino (RQ) e esperam. O rq é o mesmo do
# poetry.lock do projeto, para o job ser lido do mesmo jeito dos dois lados; o cliente do Redis
# fica o das constraints do Airflow (o formato do job não depende dele)
RUN pip install --no-cache-dir "rq==3.0.1" \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.12.txt"

COPY --chown=airflow:root dags/ /opt/airflow/dags/
