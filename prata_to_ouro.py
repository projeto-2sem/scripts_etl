from datetime import datetime
import json
import os
import boto3
import csv
import mysql.connector

s3_client = boto3.client("s3", region_name="us-east-1")


def lambda_handler(event, context):
    record = event["Records"][0]
    bucket = record["s3"]["bucket"]["name"]
    arquivo_key = record["s3"]["object"]["key"]

    if not arquivo_key.startswith("prata/"):
        return {"statusCode": 200, "body": "Ficheiro ignorado (fora da Prata)."}

    print(f"[AWS] Processando ficheiro tratado da Prata: {arquivo_key}")

    os.makedirs("/tmp", exist_ok=True)

    # Conexão direta (Blindada contra falhas nas variáveis de ambiente da AWS)
    conexao = mysql.connector.connect(
        host="32.201.10.61",
        user="root",
        password="urubu100",
        database="sentry"
    )
    cursor = conexao.cursor()

    try:
        nome_arquivo_local = arquivo_key.split("/")[-1]
        caminho_local = f"/tmp/{nome_arquivo_local}"
        s3_client.download_file(bucket, arquivo_key, caminho_local)

        dados = []
        with open(caminho_local, "r", encoding="utf-8") as arquivo:
            leitor = csv.DictReader(arquivo, delimiter=";")
            for linha in leitor:
                dados.append(linha)

        if not dados:
            return {"statusCode": 400, "body": "Ficheiro vazio na Prata."}

        mac = dados[0]["mac"]
        cursor.execute(
            "SELECT empresaId, idServidor, regiao FROM servidor WHERE mac = %s", (mac,)
        )
        ids = cursor.fetchone()

        if not ids:
            return {"statusCode": 404, "body": f"Servidor MAC {mac} não encontrado."}

        id_empresa, id_servidor, regiao_servidor = ids[0], ids[1], ids[2]
        regiao_final = regiao_servidor if regiao_servidor else "Não informada"

        cursor.execute(
            """
            SELECT tm.apelido, sm.limiteAtencao, sm.limiteCritico
            FROM servidor_medicao sm
            JOIN servidor srv ON sm.servidorId = srv.idServidor
            JOIN tipo_medicao tm ON sm.tipoMedicaoId = tm.idTipoMedicao
            WHERE srv.mac = %s
            """,
            (mac,),
        )
        resultados = cursor.fetchall()

        limites = {}
        for resultado in resultados:
            limites[resultado[0]] = {
                "atencao": resultado[1],
                "critico": resultado[2],
            }

        for linha in dados:
            linha["regiao"] = regiao_final
            linha["cpu_percent"] = float(linha["cpu_percent"])
            linha["memory_percent"] = float(linha["memory_percent"])
            linha["disk_usage"] = float(linha["disk_usage"])
            linha["net_latency_ms"] = float(linha["net_latency_ms"])
            linha["net_jitter_ms"] = float(linha["net_jitter_ms"])
            linha["network_receive_percentage"] = float(linha["network_receive_percentage"])
            linha["network_packet_loss_percentage"] = float(linha["network_packet_loss_percentage"])

            # Alerta de rede
            if "net_latency_ms" in limites:
                val = linha["net_latency_ms"]
                if val >= limites["net_latency_ms"]["critico"]:
                    linha["net_latency_alert"] = 2
                elif val >= limites["net_latency_ms"]["atencao"]:
                    linha["net_latency_alert"] = 1
                else:
                    linha["net_latency_alert"] = 0

            if "network_packet_loss_percentage" in limites:
                val = linha["network_packet_loss_percentage"]
                if val >= limites["network_packet_loss_percentage"]["critico"]:
                    linha["packet_loss_alert"] = 2
                elif val >= limites["network_packet_loss_percentage"]["atencao"]:
                    linha["packet_loss_alert"] = 1
                else:
                    linha["packet_loss_alert"] = 0

            # Alerta de CPU
            if "cpu_percent" in limites:
                cpu = linha["cpu_percent"]
                if cpu >= limites["cpu_percent"]["critico"]:
                    linha["cpu_alert"] = 2
                elif cpu >= limites["cpu_percent"]["atencao"]:
                    linha["cpu_alert"] = 1
                else:
                    linha["cpu_alert"] = 0

            # Alerta de Memória RAM
            if "memory_percent" in limites:
                ram = linha["memory_percent"]
                if ram >= limites["memory_percent"]["critico"]:
                    linha["memory_alert"] = 2
                elif ram >= limites["memory_percent"]["atencao"]:
                    linha["memory_alert"] = 1
                else:
                    linha["memory_alert"] = 0

            # Alerta de Disco
            if "disk_usage" in limites:
                disco = linha["disk_usage"]
                if disco >= limites["disk_usage"]["critico"]:
                    linha["disk_alert"] = 2
                elif disco >= limites["disk_usage"]["atencao"]:
                    linha["disk_alert"] = 1
                else:
                    linha["disk_alert"] = 0

        nome_json = nome_arquivo_local.replace("tratado_", "").replace(".csv", ".json")
        caminho_json = f"/tmp/{nome_json}"

        with open(caminho_json, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo, indent=4, ensure_ascii=False)

        caminho_s3_ouro = f"ouro/{id_empresa}/{id_servidor}/{nome_json}"
        s3_client.upload_file(caminho_json, bucket, caminho_s3_ouro)

        print(f"[SUCESSO] Camada Ouro gerada e enviada para: {caminho_s3_ouro}")
        return {"statusCode": 200, "body": "Camada Ouro processada com sucesso!"}

    finally:
        cursor.close()
        conexao.close()
