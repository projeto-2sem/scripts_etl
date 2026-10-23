import boto3
import csv
from datetime import datetime
import mysql.connector

conexao = mysql.connector.connect(
    host="localhost",
    user="root",
    password="senha",
    database="sentry"
)

s3_resource = boto3.resource("s3")
s3_client = boto3.client("s3", region_name="us-east-1")

objetos = list(s3_resource.Bucket('amzn-datalake-medalion-sentry').objects.filter(Prefix="bronze/"))

obj_mais_recente = max(objetos, key=lambda obj: obj.last_modified)

nome_arquivo = obj_mais_recente.key.split("/")[-1]

s3_resource.Bucket('amzn-datalake-medalion-sentry').download_file(
    obj_mais_recente.key,
    nome_arquivo
)


def validar_data(valor):
    try:
        datetime.strptime(valor, "%Y-%m-%d %H:%M:%S")
        return True
    except ValueError:
        return False


def validar_mac(valor):
    grupos = valor.split(":")
    if len(grupos) == 6:
        return True
    return False


def validar_valor(valor):
    valor = valor.strip()

    if valor == "" or valor.lower() == "null":
        return True

    try:
        numero = float(valor)
        return numero == numero and abs(numero) != float("inf")
    except ValueError:
        return False

def buscar_limites(mac):
    cursor = conexao.cursor()

    cursor.execute("""
        SELECT tm.apelido, sm.limite
        FROM servidor s
        JOIN servidor_medicao sm
            ON s.idServidor = sm.servidorId
        JOIN tipo_medicao tm
            ON sm.tipoMedicaoId = tm.idTipoMedicao
        WHERE s.mac = %s
        AND sm.ativo = 1
    """, (mac,))

    resultados = cursor.fetchall()
    cursor.close()

    return dict(resultados)



with open(nome_arquivo, "r", encoding="utf-8") as arquivo:
    leitor = csv.reader(arquivo, delimiter=";")
    cabecalho = next(leitor)
    
    cabecalho.append("network_receive_percentage")
    cabecalho.append("cpu_alert")
    cabecalho.append("memory_alert")
    cabecalho.append("disk_alert")
    
    dados_tratados = []

    for linha in leitor:
        if len(linha) != len(cabecalho)-4:
            continue

        if validar_data(linha[0]) == False:
            continue

        if validar_mac(linha[1]) == False:
            continue

        if linha[2].strip() == "" or linha[2].strip().lower() == "null":
            continue

        for valor in linha[3:-5]:
            if validar_valor(valor) == False:
                break
        else:
            
            recebidos = float(linha[9])
            enviados = float(linha[10])

            if recebidos + enviados > 0:
                porcentagem = recebidos / (recebidos + enviados) * 100
            else:
                porcentagem = 0

            linha.append(porcentagem)
            
            limites = buscar_limites(linha[1])

            cpu = float(linha[3])
            ram = float(linha[7])
            disco = float(linha[8])

            linha.append(cpu > limites["cpu_percent"])
            linha.append(ram > limites["memory_percent"])
            linha.append(disco > limites["disk_usage"])

            dados_tratados.append(linha)

with open("tratado_" + nome_arquivo, "w", newline="", encoding="utf-8") as arquivo:
    escritor = csv.writer(arquivo, delimiter=";")
    escritor.writerow(cabecalho)
    escritor.writerows(dados_tratados)


s3_resource.Bucket('amzn-datalake-medalion-sentry').upload_file(
    "tratado_" + nome_arquivo,
    "prata/" + "tratado_" + nome_arquivo
)