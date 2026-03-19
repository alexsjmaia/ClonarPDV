#!/bin/bash

set -euo pipefail

ORIGEM_DIR="/usr/local/pbnfce"
BACKUP_DIR="/usr/local/pbnfce_old"
USUARIO_SSH="root"
SENHA_SSH="123"

read -rp "IP de origem: " IP_ORIGEM
read -rp "IP de destino: " IP_DESTINO

if [[ -z "$IP_ORIGEM" || -z "$IP_DESTINO" ]]; then
  echo "Os IPs de origem e destino sao obrigatorios."
  exit 1
fi

if [[ "$IP_ORIGEM" == "$IP_DESTINO" ]]; then
  echo "Os IPs de origem e destino devem ser diferentes."
  exit 1
fi

echo "Clonando PDV de $IP_ORIGEM para $IP_DESTINO..."

if ! command -v sshpass >/dev/null 2>&1; then
  echo "O comando sshpass nao foi encontrado. Instale-o para usar senha fixa no SSH/SCP."
  exit 1
fi

export SSHPASS="$SENHA_SSH"

sshpass -e ssh -o StrictHostKeyChecking=no "${USUARIO_SSH}@${IP_DESTINO}" "bash -s" <<EOF
set -euo pipefail

export SSHPASS="${SENHA_SSH}"

echo "Parando processos do PDV no destino"
killall -9 spartakus_pdv_exec 2>/dev/null || true
killall -9 spartakus_troca_exec 2>/dev/null || true

echo "Preparando backup no destino"
rm -rf "$BACKUP_DIR"
if [ -d "$ORIGEM_DIR" ]; then
  mv "$ORIGEM_DIR" "$BACKUP_DIR"
fi

rm -rf "$ORIGEM_DIR"
mkdir -p "$ORIGEM_DIR"

echo "Copiando arquivos do PDV de ${IP_ORIGEM}"
sshpass -e scp -o StrictHostKeyChecking=no -r "${USUARIO_SSH}@${IP_ORIGEM}:${ORIGEM_DIR}/." "$ORIGEM_DIR"

echo "Limpando arquivos temporarios e sensiveis"
rm -f "$ORIGEM_DIR"/*.txt
rm -f "$ORIGEM_DIR"/*.dmp
rm -f "$ORIGEM_DIR"/*.log
rm -f "$ORIGEM_DIR"/*.json
rm -f "$ORIGEM_DIR"/CliSiTef.ini
rm -rf "$ORIGEM_DIR"/xml/*.txt
rm -rf "$ORIGEM_DIR"/xml/completo/*
rm -rf "$ORIGEM_DIR"/xml/log/*
rm -rf "$ORIGEM_DIR"/xml/offline/*
rm -rf "$ORIGEM_DIR"/xml/rejeitadas/*
rm -rf "$ORIGEM_DIR"/xml/retorno/*
rm -rf "$ORIGEM_DIR"/dirTempSitef/*

if [ -f "$BACKUP_DIR/CliSiTef.ini" ]; then
  cp "$BACKUP_DIR/CliSiTef.ini" "$ORIGEM_DIR/"
fi

echo "Clonagem concluida com sucesso."
EOF
