import os
import shutil
import subprocess
import sys
from getpass import getpass


USUARIO_SSH = "root"
SENHA_SSH = "260803"
IP_ORIGEM = ""
IP_DESTINO = ""
NUMERO_PDV = ""
NUMERO_NOTA = ""
NUMERO_SERIE = ""
NUMERO_TERMINAL = ""
SENHA_MYSQL = ""
ORIGEM_DIR = "/usr/local/pbnfce"
BACKUP_DIR = "/usr/local/pbnfce_old"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BANCOS = [
    "db_cargas",
    "db_pdv_cadastros",
    "db_pdv_config",
    "db_pdv_fiscal",
    "db_pdv_vendas",
]


def perguntar_ip(texto):
    valor = input(texto).strip()
    if not valor:
        print("Os IPs de origem e destino sao obrigatorios.")
        sys.exit(1)
    return valor


def localizar_executavel(nome):
    candidatos = [
        os.path.join(BASE_DIR, "{}.exe".format(nome)),
        os.path.join(BASE_DIR, nome),
        os.path.join(BASE_DIR, "tools", "{}.exe".format(nome)),
        os.path.join(BASE_DIR, "tools", nome),
        shutil.which(nome),
        shutil.which("{}.exe".format(nome)),
    ]

    for candidato in candidatos:
        if candidato and os.path.exists(candidato):
            return candidato

    return None


def validar_dependencias():
    faltando = []

    if localizar_executavel("plink") is None:
        faltando.append("plink")

    if faltando:
        print("Ferramentas obrigatorias nao encontradas: {}.".format(", ".join(faltando)))
        print('Coloque plink.exe na mesma pasta do script, em "tools", ou no PATH do Windows.')
        sys.exit(1)


def executar(comando, descricao):
    print(descricao)
    resultado = subprocess.run(comando)
    if resultado.returncode != 0:
        print("Falha durante a etapa: {}.".format(descricao))
        sys.exit(resultado.returncode)


def executar_plink(plink, ip, script, descricao):
    executar(
        [
            plink,
            "-ssh",
            "-batch",
            "-pw",
            SENHA_SSH,
            "{}@{}".format(USUARIO_SSH, ip),
            script,
        ],
        descricao,
    )


def escapar_shell(valor):
    return valor.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")


def garantir_host_confiavel(plink, ip):
    print("Validando chave SSH de {}...".format(ip))
    comando = 'echo y | "{0}" -ssh -pw {1} {2}@{3} exit'.format(plink, SENHA_SSH, USUARIO_SSH, ip)
    resultado = subprocess.run(
        comando,
        shell=True,
        capture_output=True,
        text=True,
    )

    if resultado.returncode != 0:
        saida = "\n".join(
            parte.strip()
            for parte in [resultado.stdout, resultado.stderr]
            if parte and parte.strip()
        )
        if "Store key in cache?" in saida and "Access granted" in saida:
            return
        print("Falha ao validar a chave SSH de {}.".format(ip))
        if saida:
            print(saida)
        sys.exit(resultado.returncode)


def main():
    global IP_ORIGEM, IP_DESTINO, NUMERO_PDV, NUMERO_NOTA, NUMERO_SERIE, NUMERO_TERMINAL, SENHA_MYSQL

    validar_dependencias()
    plink = localizar_executavel("plink")

    IP_ORIGEM = perguntar_ip("IP de origem: ")
    IP_DESTINO = perguntar_ip("IP de destino: ")
    NUMERO_PDV = perguntar_ip("Numero do PDV (3 numeros): ")
    NUMERO_NOTA = perguntar_ip("Numero da nota: ")
    NUMERO_SERIE = perguntar_ip("Numero da serie: ")
    NUMERO_TERMINAL = perguntar_ip("Numero do terminal (ex.: AA123456): ")
    SENHA_MYSQL = getpass("Senha do MySQL: ").strip()

    if IP_ORIGEM == IP_DESTINO:
        print("Os IPs de origem e destino devem ser diferentes.")
        sys.exit(1)

    if not SENHA_MYSQL:
        print("A senha do MySQL e obrigatoria.")
        sys.exit(1)

    if not NUMERO_PDV.isdigit() or len(NUMERO_PDV) != 3:
        print("O numero do PDV deve conter exatamente 3 numeros.")
        sys.exit(1)

    if not NUMERO_NOTA.isdigit():
        print("O numero da nota deve conter apenas numeros.")
        sys.exit(1)

    if not NUMERO_SERIE.isdigit():
        print("O numero da serie deve conter apenas numeros.")
        sys.exit(1)

    if len(NUMERO_TERMINAL) != 8 or not NUMERO_TERMINAL[:2].isalpha() or not NUMERO_TERMINAL[2:].isdigit():
        print("O numero do terminal deve estar no formato AA123456.")
        sys.exit(1)

    garantir_host_confiavel(plink, IP_ORIGEM)
    garantir_host_confiavel(plink, IP_DESTINO)

    print("Clonando PDV de {} para {}...".format(IP_ORIGEM, IP_DESTINO))
    senha_ssh_escapada = escapar_shell(SENHA_SSH)
    senha_mysql_escapada = escapar_shell(SENHA_MYSQL)
    bancos_join = " ".join(BANCOS)

    script_destino = "\n".join(
        [
            "set -e",
            "",
            'SSH_PASS="{0}"'.format(senha_ssh_escapada),
            'MYSQL_PASS="{0}"'.format(senha_mysql_escapada),
            'ORIGEM_IP="{0}"'.format(IP_ORIGEM),
            'ORIGEM_DIR="{0}"'.format(ORIGEM_DIR),
            'BACKUP_DIR="{0}"'.format(BACKUP_DIR),
            'NUMERO_PDV="{0}"'.format(NUMERO_PDV),
            'NUMERO_NOTA="{0}"'.format(NUMERO_NOTA),
            'NUMERO_SERIE="{0}"'.format(NUMERO_SERIE),
            'NUMERO_TERMINAL="{0}"'.format(NUMERO_TERMINAL),
            'BANCOS="{0}"'.format(bancos_join),
            "",
            'if ! command -v sshpass >/dev/null 2>&1; then',
            '  echo "O pacote sshpass nao esta instalado no destino."',
            "  exit 1",
            "fi",
            "",
            'ORIGEM_TEM_RSYNC=0',
            'DESTINO_TEM_RSYNC=0',
            'if command -v rsync >/dev/null 2>&1; then DESTINO_TEM_RSYNC=1; fi',
            'if sshpass -p "$SSH_PASS" ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "root@$ORIGEM_IP" "command -v rsync >/dev/null 2>&1"; then ORIGEM_TEM_RSYNC=1; fi',
            "",
            'echo "Parando processos do PDV no destino"',
            "killall -9 spartakus_pdv_exec 2>/dev/null || true",
            "killall -9 spartakus_troca_exec 2>/dev/null || true",
            "",
            'echo "Preparando backup no destino"',
            'rm -rf "$BACKUP_DIR"',
            'if [ -d "$ORIGEM_DIR" ]; then mv "$ORIGEM_DIR" "$BACKUP_DIR"; fi',
            'rm -rf "$ORIGEM_DIR"',
            'mkdir -p "$ORIGEM_DIR"',
            "",
            'echo "Copiando arquivos do PDV diretamente da origem"',
            'if [ "$ORIGEM_TEM_RSYNC" -eq 1 ] && [ "$DESTINO_TEM_RSYNC" -eq 1 ]; then',
            '  echo "Usando rsync para copiar os arquivos"',
            '  RSYNC_RSH="sshpass -p \\"$SSH_PASS\\" ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"',
            '  export RSYNC_RSH',
            '  rsync -avz --info=progress2 --delete "root@$ORIGEM_IP:$ORIGEM_DIR/" "$ORIGEM_DIR/"',
            "else",
            '  echo "rsync nao disponivel em origem ou destino, usando scp com compressao"',
            '  sshpass -p "$SSH_PASS" scp -v -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -C -r "root@$ORIGEM_IP:$ORIGEM_DIR/." "$ORIGEM_DIR"',
            "fi",
            "",
            'echo "Limpando arquivos temporarios e sensiveis"',
            'rm -f "$ORIGEM_DIR"/*.txt',
            'rm -f "$ORIGEM_DIR"/*.dmp',
            'rm -f "$ORIGEM_DIR"/*.log',
            'rm -f "$ORIGEM_DIR"/*.json',
            'rm -f "$ORIGEM_DIR"/CliSiTef.ini',
            'rm -rf "$ORIGEM_DIR"/xml/*.txt',
            'rm -rf "$ORIGEM_DIR"/xml/completo/*',
            'rm -rf "$ORIGEM_DIR"/xml/log/*',
            'rm -rf "$ORIGEM_DIR"/xml/offline/*',
            'rm -rf "$ORIGEM_DIR"/xml/rejeitadas/*',
            'rm -rf "$ORIGEM_DIR"/xml/retorno/*',
            'rm -rf "$ORIGEM_DIR"/dirTempSitef/*',
            'if [ -f "$BACKUP_DIR/CliSiTef.ini" ]; then cp "$BACKUP_DIR/CliSiTef.ini" "$ORIGEM_DIR/"; fi',
            "",
            'for banco in $BANCOS; do',
            '  echo "Clonando banco $banco"',
            '  sshpass -p "$SSH_PASS" ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "root@$ORIGEM_IP" "mysqldump -uroot -p\\"$MYSQL_PASS\\" \\"$banco\\"" | mysql -uroot -p"$MYSQL_PASS" "$banco"',
            "done",
            "",
            'echo "Truncando tabelas do banco db_pdv_vendas no destino"',
            'mysql -uroot -p"$MYSQL_PASS" db_pdv_vendas -Nse "SET FOREIGN_KEY_CHECKS=0; SHOW TABLES;" | while read -r tabela; do',
            '  if [ -n "$tabela" ]; then',
            '    mysql -uroot -p"$MYSQL_PASS" db_pdv_vendas -e "TRUNCATE TABLE \\`$tabela\\`;"',
            "  fi",
            "done",
            'mysql -uroot -p"$MYSQL_PASS" db_pdv_vendas -e "SET FOREIGN_KEY_CHECKS=1;"',
            "",
            'echo "Atualizando codigoCaixa no destino"',
            'mysql -uroot -p"$MYSQL_PASS" -e "UPDATE \\`db_pdv_config\\`.\\`tb_caixa\\` SET \\`codigoCaixa\\` = \\"$NUMERO_PDV\\" WHERE (\\`id\\` = \\"1\\");"',
            "",
            'echo "Atualizando numero da nota e serie no destino"',
            'mysql -uroot -p"$MYSQL_PASS" -e "UPDATE \\`db_pdv_config\\`.\\`tb_nfce\\` SET \\`valor\\` = \\"$NUMERO_NOTA\\" WHERE (\\`config\\` = \\"NUMERO_NOTA\\");"',
            'mysql -uroot -p"$MYSQL_PASS" -e "UPDATE \\`db_pdv_config\\`.\\`tb_nfce\\` SET \\`valor\\` = \\"$NUMERO_SERIE\\" WHERE (\\`config\\` = \\"SERIE\\");"',
            'mysql -uroot -p"$MYSQL_PASS" -e "UPDATE \\`db_pdv_config\\`.\\`tb_nfce\\` SET \\`valor\\` = \\"$NUMERO_PDV\\" WHERE (\\`config\\` = \\"NUMERO_PDV\\");"',
            "",
            'echo "Atualizando numero_terminal no destino"',
            'mysql -uroot -p"$MYSQL_PASS" -e "UPDATE \\`db_pdv_config\\`.\\`tb_tef\\` SET \\`numero_terminal\\` = \\"$NUMERO_TERMINAL\\" WHERE (\\`id\\` = \\"1\\");"',
            "",
            'echo "Clonagem concluida com sucesso."',
        ]
    )

    executar_plink(plink, IP_DESTINO, script_destino, "Executando clonagem direta no destino")


if __name__ == "__main__":
    main()
