import boto3
import csv
import json
import mysql.connector

bucket = "amzn-datalake-medalion-sentry"

s3_resource = boto3.resource("s3")
s3_client = boto3.client("s3", region_name="us-east-1")

conexao = mysql.connector.connect(
    host="localhost",
    user="root",
    password="SUA_SENHA",
    database="sentry"
)

cursor = conexao.cursor()

objetos = list(s3_resource.Bucket(bucket).objects.filter(Prefix="prata/"))

arquivo_mais_recente = max(objetos, key=lambda arquivo: arquivo.last_modified)

s3_client.download_file(bucket, arquivo_mais_recente.key, "/tmp/silver.csv")

dados = []

with open("/tmp/silver.csv", "r", encoding="utf-8") as arquivo:
    leitor = csv.DictReader(arquivo, delimiter=";")

    for linha in leitor:
        dados.append(linha)

mac = dados[0]["mac"]

cursor.execute(
    "SELECT empresaId, idServidor FROM servidor WHERE mac = %s",
    (mac,)
)

ids = cursor.fetchone()

id_empresa = ids[0]
id_servidor = ids[1]

for linha in dados:
    recebidos = float(linha["net_bytes_recv"])
    enviados = float(linha["net_bytes_sent"])

    total = recebidos + enviados

    if total > 0:
        linha["network_receive_percentage"] = round(recebidos / total * 100, 2)
    else:
        linha["network_receive_percentage"] = 0

nome_arquivo = arquivo_mais_recente.key.split("/")[-1].replace(".csv", ".json")

caminho_json = f"/tmp/{nome_arquivo}"

with open(caminho_json, "w", encoding="utf-8") as arquivo:
    json.dump(dados, arquivo, indent=4, ensure_ascii=False)

caminho_s3 = f"ouro/{id_empresa}/{id_servidor}/{nome_arquivo}"

s3_client.upload_file(caminho_json, bucket, caminho_s3)

cursor.close()
conexao.close()

print("Arquivo Gold gerado com sucesso!")