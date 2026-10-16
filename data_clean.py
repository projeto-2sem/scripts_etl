import boto3
import csv
from datetime import datetime

s3_resource = boto3.resource("s3")
s3_client = boto3.client("s3", region_name="us-east-1")

objetos = list(s3_resource.Bucket('amzn-datalake-medalion-sentry').objects.filter(Prefix="bronze/"))

if not objetos:
    print("Nenhum arquivo encontrado na Bronze.")
    exit()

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


with open(nome_arquivo, "r", encoding="utf-8") as arquivo:
    leitor = csv.reader(arquivo, delimiter=";")
    cabecalho = next(leitor)

    dados_tratados = []

    for linha in leitor:
        if len(linha) != len(cabecalho):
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
            dados_tratados.append(linha)


with open("tratado_" + nome_arquivo, "w", newline="", encoding="utf-8") as arquivo:
    escritor = csv.writer(arquivo, delimiter=";")
    escritor.writerow(cabecalho)
    escritor.writerows(dados_tratados)


s3_resource.Bucket('amzn-datalake-medalion-sentry').upload_file(
    "tratado_" + nome_arquivo,
    "prata/" +"tratado_" + nome_arquivo
)