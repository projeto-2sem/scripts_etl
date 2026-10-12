import boto3
import csv
import json

s3_resource = boto3.resource("s3")
s3_client = boto3.client("s3", region_name="us-east-1")

objetos = list(s3_resource.Bucket("bucket-sentry").objects.filter(Prefix="silver/"))

if not objetos:
    print("Nenhum arquivo encontrado na Silver.")
    exit()

ultimo_adicionado = max(objetos, key=lambda obj: obj.last_modified)

nome_arquivo = ultimo_adicionado.key.split("/")[-1]

s3_resource.Bucket("bucket-sentry").download_file(
    ultimo_adicionado.key,
    nome_arquivo
)

dados = []

with open(nome_arquivo, "r", encoding="utf-8") as arquivo:
    leitor = csv.DictReader(arquivo, delimiter=";")

    for linha in leitor:
        dados.append(linha)

nome_json = nome_arquivo.replace(".csv", ".json")

with open(nome_json, "w", encoding="utf-8") as arquivo:
    json.dump(dados, arquivo, indent=4, ensure_ascii=False)

s3_client.upload_file(
    nome_json,
    "bucket-sentry",
    "gold/" + nome_json
)

print("Arquivo JSON enviado para a Gold:", nome_json)