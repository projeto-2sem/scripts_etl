from datetime import datetime
import json
import os
import boto3
import csv

s3_client = boto3.client("s3", region_name="us-east-1")


def validar_data(valor):
    try:
        datetime.strptime(valor, "%Y-%m-%d %H:%M:%S")
        return True
    except ValueError:
        return False


def validar_mac(valor):
    grupos = valor.split(":")
    return len(grupos) == 6


def validar_valor(valor):
    valor = valor.strip()
    if valor == "" or valor.lower() == "null":
        return True
    try:
        numero = float(valor)
        return numero == numero and abs(numero) != float("inf")
    except ValueError:
        return False


def lambda_handler(event, context):
    record = event["Records"][0]
    bucket = record["s3"]["bucket"]["name"]
    arquivo_key = record["s3"]["object"]["key"]

    if not arquivo_key.startswith("bronze/"):
        return {"statusCode": 200, "body": "Ficheiro ignorado (fora da Bronze)."}

    print(f"[AWS] Processando ficheiro bruto da Bronze: {arquivo_key}")

    os.makedirs("/tmp", exist_ok=True)

    nome_arquivo = arquivo_key.split("/")[-1]
    caminho_local = f"/tmp/{nome_arquivo}"

    s3_client.download_file(bucket, arquivo_key, caminho_local)

    dados_tratados = []
    latencia_anterior = None  

    with open(caminho_local, "r", encoding="utf-8") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=";")
        
        for linha in leitor:
            if not validar_data(linha.get("timestamp", "")):
                continue
            if not validar_mac(linha.get("mac", "")):
                continue

            # Valida se os valores numéricos principais são válidos
            valido = True
            for chave, valor in linha.items():
                if chave not in ["timestamp", "mac", "hostname"] and not chave.startswith("processo_"):
                    if not validar_valor(valor):
                        valido = False
                        break
            if not valido:
                continue

            # 1. Porcentagem de recebimento de bytes
            recebidos_bytes = float(linha["net_bytes_recv"])
            enviados_bytes = float(linha["net_bytes_sent"])
            total_bytes = recebidos_bytes + enviados_bytes
            
            if total_bytes > 0:
                porcentagem_rede = round(recebidos_bytes / total_bytes * 100, 2)
            else:
                porcentagem_rede = 0

            # 2. Porcentagem de Pacotes Perdidos
            drops_in = float(linha["net_drops_in"])
            drops_out = float(linha["net_drops_out"])
            total_drops = drops_in + drops_out

            packets_recv = float(linha["net_packets_recv"])
            packets_sent = float(linha["net_packets_sent"])
            total_pacotes = packets_recv + packets_sent

            if total_pacotes > 0:
                packet_loss_percentage = round((total_drops / total_pacotes) * 100, 2)
            else:
                packet_loss_percentage = 0

            # 3. Cálculo do Jitter (Variação da Latência em ms)
            latencia_atual = float(linha["net_latency_ms"])
            if latencia_anterior is not None:
                # Jitter é a diferença absoluta entre a latência atual e a anterior
                jitter_ms = round(abs(latencia_atual - latencia_anterior), 2)
            else:
                
                jitter_ms = 0.0
            
   
            latencia_anterior = latencia_atual

           
            linha["network_receive_percentage"] = porcentagem_rede
            linha["network_packet_loss_percentage"] = packet_loss_percentage
            linha["net_jitter_ms"] = jitter_ms  
            linha["cpu_alert"] = 0
            linha["memory_alert"] = 0
            linha["disk_alert"] = 0

            dados_tratados.append(linha)

    if not dados_tratados:
        return {"statusCode": 400, "body": "Nenhum dado válido encontrado no ficheiro."}

    cabecalho_final = list(dados_tratados[0].keys())

    nome_tratado = f"tratado_{nome_arquivo}"
    caminho_tratado_local = f"/tmp/{nome_tratado}"

    with open(caminho_tratado_local, "w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=cabecalho_final, delimiter=";")
        escritor.writeheader()
        escritor.writerows(dados_tratados)

    caminho_s3_prata = f"prata/{nome_tratado}"
    s3_client.upload_file(caminho_tratado_local, bucket, caminho_s3_prata)

    print(f"[SUCESSO] Camada Prata gerada e enviada para: {caminho_s3_prata}")
    return {"statusCode": 200, "body": "Processado com sucesso na Prata!"}