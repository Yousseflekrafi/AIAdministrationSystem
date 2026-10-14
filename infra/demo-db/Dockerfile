# syntax=docker/dockerfile:1
# Demo customer database. The init scripts are baked into the image (not bind-mounted)
# and Windows CRLF line endings are stripped: a CRLF shebang makes Postgres abort its
# first-start initialisation half-way, leaving a database without data or the aap_app role.
ARG POSTGRES_IMAGE=postgres:16-alpine
FROM ${POSTGRES_IMAGE}
COPY 01-schema.sql 02-seed.sh 03-app-role.sh /docker-entrypoint-initdb.d/
RUN sed -i 's/\r$//' /docker-entrypoint-initdb.d/* \
    && chmod 755 /docker-entrypoint-initdb.d/*.sh
