import boto3
import csv
import json
import mysql.connector

s3_resource = boto3.resource("s3")
s3_client = boto3.client("s3", region_name="us-east-1")

conexao = mysql.connector.connect(
    host="localhost",
    user="root",
    password="Rml_1505",
    database="sentry"
)

cursor = conexao.cursor()

objetos = list(s3_resource.Bucket("amzn-datalake-medalion-sentry").objects.filter(Prefix="prata/"))

if not objetos:
    print("Nenhum arquivo encontrado na Silver.")
    exit()

ultimo_adicionado = max(objetos, key=lambda obj: obj.last_modified)

nome_arquivo = ultimo_adicionado.key.split("/")[-1]

s3_resource.Bucket("amzn-datalake-medalion-sentry").download_file(
    ultimo_adicionado.key,
    nome_arquivo
)



dados = []

with open(nome_arquivo, "r", encoding="utf-8") as arquivo:
    leitor = csv.DictReader(arquivo, delimiter=";")
    for linha in leitor:
        dados.append(linha)

mac = dados[0]["mac"]

cursor.execute("SELECT empresaId, idServidor FROM servidor WHERE mac = %s", (mac,))

ids = cursor.fetchone()

id_empresa = str(ids[0])
id_servidor = str(ids[1])


nome_json = nome_arquivo.replace(".csv", ".json")

with open(nome_json, "w", encoding="utf-8") as arquivo:
    json.dump(dados, arquivo, indent=4, ensure_ascii=False)

s3_client.upload_file(
    nome_json,
    "amzn-datalake-medalion-sentry",
    "ouro/" + id_empresa +"/"+id_servidor + "/"+ nome_json
)

print("Arquivo JSON enviado para a Gold:", nome_json)