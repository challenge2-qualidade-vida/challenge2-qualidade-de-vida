# Migrações do PostgreSQL (migracoes/V<n>__descricao.sql) dentro da imagem do Flyway.
# Construída com o contexto em migracoes/: docker build -f k8s/imagens/migracoes.Dockerfile migracoes
FROM flyway/flyway:11

COPY . /flyway/sql
