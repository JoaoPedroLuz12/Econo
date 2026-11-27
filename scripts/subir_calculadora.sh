#!/usr/bin/env bash
# Baixa, monta e sobe a Calculadora de Tributos da Receita Federal (perfil offline) em http://localhost:8080.
# Requer Java 25 e acesso à internet na primeira execução (Maven baixa as dependências).
#
#   scripts/subir_calculadora.sh            # usa ../calculadora-rtc-regime-regular
#   CALC_DIR=/outro/lugar scripts/subir_calculadora.sh
set -euo pipefail

CALC_DIR="${CALC_DIR:-$(cd "$(dirname "$0")/../.." && pwd)/calculadora-rtc-regime-regular}"
REPO="https://github.com/ReceitaFederal/calculadora-rtc-regime-regular"

if ! java -version 2>&1 | grep -qE 'version "(2[5-9]|[3-9][0-9])'; then
  echo "A calculadora exige Java 25 ou superior. Java encontrado:" >&2
  java -version >&2 || true
  exit 1
fi

if [ ! -d "$CALC_DIR/.git" ]; then
  git clone --depth 1 "$REPO" "$CALC_DIR"
fi
cd "$CALC_DIR"

if [ ! -f calculadora/db/calculadora-pro.db ]; then
  mkdir -p calculadora/db
  ./mvnw flyway:migrate -Dflyway.configFiles=./flyway/flyway-pro.conf --batch-mode --errors -q
fi

if [ ! -f target/api-regime-geral.jar ]; then
  ./mvnw clean package -DskipTests --batch-mode -q
fi

echo "Subindo a calculadora em http://localhost:8080/api (Ctrl+C para parar)"
exec java -Dspring.profiles.active=offline -jar target/api-regime-geral.jar
