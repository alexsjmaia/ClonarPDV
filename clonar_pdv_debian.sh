#!/bin/bash

set -euo pipefail

USUARIO_SSH="root"
SENHA_SSH="260803"
ORIGEM_DIR="/usr/local/pbnfce"
BACKUP_DIR="/usr/local/pbnfce_old"
BANCOS=(
  "db_cargas"
  "db_pdv_cadastros"
  "db_pdv_config"
  "db_pdv_fiscal"
  "db_pdv_vendas"
)

read -rp "IP de origem: " IP_ORIGEM
read -rp "IP de destino: " IP_DESTINO
read -rp "Numero do PDV (3 numeros): " NUMERO_PDV
read -rp "Numero da nota: " NUMERO_NOTA
read -rp "Numero da serie: " NUMERO_SERIE
read -rp "Numero do terminal (ex.: AA123456): " NUMERO_TERMINAL
read -rsp "Senha do MySQL: " SENHA_MYSQL
echo

if [[ -z "$IP_ORIGEM" || -z "$IP_DESTINO" ]]; then
  echo "Os IPs de origem e destino sao obrigatorios."
  exit 1
fi

if [[ "$IP_ORIGEM" == "$IP_DESTINO" ]]; then
  echo "Os IPs de origem e destino devem ser diferentes."
  exit 1
fi

if [[ -z "$SENHA_MYSQL" ]]; then
  echo "A senha do MySQL e obrigatoria."
  exit 1
fi

if [[ ! "$NUMERO_PDV" =~ ^[0-9]{3}$ ]]; then
  echo "O numero do PDV deve conter exatamente 3 numeros."
  exit 1
fi

if [[ ! "$NUMERO_NOTA" =~ ^[0-9]+$ ]]; then
  echo "O numero da nota deve conter apenas numeros."
  exit 1
fi

if [[ ! "$NUMERO_SERIE" =~ ^[0-9]+$ ]]; then
  echo "O numero da serie deve conter apenas numeros."
  exit 1
fi

if [[ ! "$NUMERO_TERMINAL" =~ ^[A-Za-z]{2}[0-9]{6}$ ]]; then
  echo "O numero do terminal deve estar no formato AA123456."
  exit 1
fi

if [[ "$(hostname -I 2>/dev/null)" != *"$IP_DESTINO"* ]]; then
  echo "Aviso: este servidor nao parece ter o IP de destino $IP_DESTINO."
  echo "O script foi pensado para ser executado no PDV destino."
fi

if ! command -v sshpass >/dev/null 2>&1; then
  echo "O pacote sshpass nao esta instalado."
  exit 1
fi

echo "Testando acesso SSH a origem..."
sshpass -p "$SENHA_SSH" ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "${USUARIO_SSH}@${IP_ORIGEM}" "exit"

echo "Parando processos do PDV no destino..."
killall -9 spartakus_pdv_exec 2>/dev/null || true
killall -9 spartakus_troca_exec 2>/dev/null || true

echo "Preparando backup no destino..."
rm -rf "$BACKUP_DIR"
if [[ -d "$ORIGEM_DIR" ]]; then
  mv "$ORIGEM_DIR" "$BACKUP_DIR"
fi
rm -rf "$ORIGEM_DIR"
mkdir -p "$ORIGEM_DIR"

ORIGEM_TEM_RSYNC=0
DESTINO_TEM_RSYNC=0

if command -v rsync >/dev/null 2>&1; then
  DESTINO_TEM_RSYNC=1
fi

if sshpass -p "$SENHA_SSH" ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "${USUARIO_SSH}@${IP_ORIGEM}" "command -v rsync >/dev/null 2>&1"; then
  ORIGEM_TEM_RSYNC=1
fi

echo "Copiando arquivos do PDV..."
if [[ "$ORIGEM_TEM_RSYNC" -eq 1 && "$DESTINO_TEM_RSYNC" -eq 1 ]]; then
  echo "Usando rsync para copiar os arquivos."
  export RSYNC_RSH="sshpass -p \"$SENHA_SSH\" ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
  rsync -avz --info=progress2 --delete "${USUARIO_SSH}@${IP_ORIGEM}:${ORIGEM_DIR}/" "${ORIGEM_DIR}/"
else
  echo "rsync nao disponivel em origem ou destino, usando scp com compressao."
  sshpass -p "$SENHA_SSH" scp -v -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -C -r "${USUARIO_SSH}@${IP_ORIGEM}:${ORIGEM_DIR}/." "$ORIGEM_DIR"
fi

echo "Limpando arquivos temporarios e sensiveis..."
rm -f "$ORIGEM_DIR"/*.txt
rm -f "$ORIGEM_DIR"/*.dmp
rm -f "$ORIGEM_DIR"/*.log
rm -f "$ORIGEM_DIR"/*.json
rm -f "$ORIGEM_DIR"/CliSiTef.ini
rm -f "$ORIGEM_DIR"/xml/*.txt
rm -rf "$ORIGEM_DIR"/xml/completo/*
rm -rf "$ORIGEM_DIR"/xml/log/*
rm -rf "$ORIGEM_DIR"/xml/offline/*
rm -rf "$ORIGEM_DIR"/xml/rejeitadas/*
rm -rf "$ORIGEM_DIR"/xml/retorno/*
rm -rf "$ORIGEM_DIR"/dirTempSitef/*

if [[ -f "$BACKUP_DIR/CliSiTef.ini" ]]; then
  cp "$BACKUP_DIR/CliSiTef.ini" "$ORIGEM_DIR/"
fi

for banco in "${BANCOS[@]}"; do
  echo "Clonando banco $banco..."
  sshpass -p "$SENHA_SSH" ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "${USUARIO_SSH}@${IP_ORIGEM}" \
    "mysqldump -uroot -p\"$SENHA_MYSQL\" \"$banco\"" | mysql -uroot -p"$SENHA_MYSQL" "$banco"
done

echo "Truncando tabelas do banco db_pdv_vendas no destino..."
mysql -uroot -p"$SENHA_MYSQL" db_pdv_vendas -Nse "SET FOREIGN_KEY_CHECKS=0; SHOW TABLES;" | while read -r tabela; do
  if [[ -n "$tabela" ]]; then
    mysql -uroot -p"$SENHA_MYSQL" db_pdv_vendas -e "TRUNCATE TABLE \`$tabela\`;"
  fi
done
mysql -uroot -p"$SENHA_MYSQL" db_pdv_vendas -e "SET FOREIGN_KEY_CHECKS=1;"

echo "Atualizando codigoCaixa no destino..."
mysql -uroot -p"$SENHA_MYSQL" -e "UPDATE \`db_pdv_config\`.\`tb_caixa\` SET \`codigoCaixa\` = '$NUMERO_PDV' WHERE (\`id\` = '1');"

echo "Atualizando numero da nota e serie no destino..."
mysql -uroot -p"$SENHA_MYSQL" -e "UPDATE \`db_pdv_config\`.\`tb_nfce\` SET \`valor\` = '$NUMERO_NOTA' WHERE (\`config\` = 'NUMERO_NOTA');"
mysql -uroot -p"$SENHA_MYSQL" -e "UPDATE \`db_pdv_config\`.\`tb_nfce\` SET \`valor\` = '$NUMERO_SERIE' WHERE (\`config\` = 'SERIE');"
mysql -uroot -p"$SENHA_MYSQL" -e "UPDATE \`db_pdv_config\`.\`tb_nfce\` SET \`valor\` = '$NUMERO_PDV' WHERE (\`config\` = 'NUMERO_PDV');"

echo "Atualizando numero_terminal no destino..."
mysql -uroot -p"$SENHA_MYSQL" -e "UPDATE \`db_pdv_config\`.\`tb_tef\` SET \`numero_terminal\` = '$NUMERO_TERMINAL' WHERE (\`id\` = '1');"

echo "Clonagem concluida com sucesso."
