from datetime import datetime
import json
import os
import boto3
import csv
import mysql.connector

s3_client = boto3.client("s3", region_name="us-east-1")


def calcular_regressao_e_risco(valores, limite_critico=80.0):
    n = len(valores)
    if n == 0:
        return [], [], "y = 0.0x + 0.0", 0.0, 0.0

    xs = list(range(n))
    soma_x = sum(xs)
    soma_y = sum(valores)
    media_x = soma_x / n
    media_y = soma_y / n

    numerador = sum((xs[i] - media_x) * (valores[i] - media_y) for i in range(n))
    denominador = sum((xs[i] - media_x) ** 2 for i in range(n))

    inclinacao = numerador / denominador if denominador != 0 else 0.0
    intercepto = media_y - inclinacao * media_x

    total_pontos = n + 2
    tendencia = []
    risco = []

    for idx in range(total_pontos):
        proj = round(intercepto + inclinacao * idx, 2)
        tendencia.append(proj)

        base_risco = (proj / limite_critico) * 80.0 if limite_critico > 0 else 0.0
        aceleracao_risco = max(0.0, inclinacao) * 5.0
        valor_risco = round(max(0.0, min(100.0, base_risco + aceleracao_risco)), 1)
        risco.append(valor_risco)

    sinal = "+" if inclinacao >= 0 else "-"
    equacao = f"y = {sinal}{abs(inclinacao):.2f}x + {intercepto:.2f}"
    return tendencia, risco, equacao, round(inclinacao, 2), risco[n - 1]


def montar_bloco_componente(registros, campo_valor, campo_alerta, unidade, sufixo_taxa, limite_padrao, info_diagnostico):
    ultimos = registros[-15:]
    valores = [float(r[campo_valor]) for r in ultimos]
    labels = [f"T-{len(valores) - 1 - i}" if i < len(valores) - 1 else "Atual" for i in range(len(valores))] + ["+1", "+2"]
    real = valores + [None, None]

    tendencia, risco, equacao, taxa, risco_atual = calcular_regressao_e_risco(valores, limite_padrao)
    ultimo_registro = registros[-1]
    nivel_alerta = int(ultimo_registro.get(campo_alerta, 0))
    valor_atual = valores[-1]

    if nivel_alerta >= 2 or risco_atual >= 80:
        cor = "#ef4444"
        badge_texto = "CRÍTICO"
        badge_cor = "#ef4444"
        ruptura = "8 Dias"
    elif nivel_alerta == 1 or risco_atual >= 50:
        cor = "#facc15"
        badge_texto = "ATENÇÃO"
        badge_cor = "#facc15"
        ruptura = "31 Dias"
    else:
        cor = "#22c55e"
        badge_texto = "ESTÁVEL"
        badge_cor = "#22c55e"
        ruptura = "Estável (>30d)"

    sinal_taxa = "+" if taxa >= 0 else ""
    processo_destaque = ultimo_registro.get("processo_1") or "processo do sistema"

    return {
        "labels": labels,
        "real": real,
        "tendencia": tendencia,
        "risco": risco,
        "equacao": equacao,
        "kpi1": f"{valor_atual}{unidade}",
        "cor1": cor,
        "kpi2": f"{sinal_taxa}{taxa}{sufixo_taxa}",
        "cor2": cor,
        "kpi3": ruptura,
        "cor3": cor,
        "badgeTexto": badge_texto,
        "badgeCor": badge_cor,
        "diagnostico": info_diagnostico["diagnostico"].format(taxa=f"{sinal_taxa}{taxa}", processo=processo_destaque),
        "impacto": info_diagnostico["impacto"],
        "recomendacao": info_diagnostico["recomendacao"]
    }


def lambda_handler(event, context):
    record = event["Records"][0]
    bucket = record["s3"]["bucket"]["name"]
    arquivo_key = record["s3"]["object"]["key"]

    if not arquivo_key.startswith("prata/"):
        return {"statusCode": 200, "body": "Ficheiro ignorado (fora da Prata)."}

    print(f"[AWS] Processando ficheiro tratado da Prata: {arquivo_key}")

    os.makedirs("/tmp", exist_ok=True)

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

            if "cpu_percent" in limites:
                cpu = linha["cpu_percent"]
                if cpu >= limites["cpu_percent"]["critico"]:
                    linha["cpu_alert"] = 2
                elif cpu >= limites["cpu_percent"]["atencao"]:
                    linha["cpu_alert"] = 1
                else:
                    linha["cpu_alert"] = 0

            if "memory_percent" in limites:
                ram = linha["memory_percent"]
                if ram >= limites["memory_percent"]["critico"]:
                    linha["memory_alert"] = 2
                elif ram >= limites["memory_percent"]["atencao"]:
                    linha["memory_alert"] = 1
                else:
                    linha["memory_alert"] = 0

            if "disk_usage" in limites:
                disco = linha["disk_usage"]
                if disco >= limites["disk_usage"]["critico"]:
                    linha["disk_alert"] = 2
                elif disco >= limites["disk_usage"]["atencao"]:
                    linha["disk_alert"] = 1
                else:
                    linha["disk_alert"] = 0

        limite_cpu = float(limites["cpu_percent"]["critico"]) if "cpu_percent" in limites else 80.0
        limite_ram = float(limites["memory_percent"]["critico"]) if "memory_percent" in limites else 80.0
        limite_disco = float(limites["disk_usage"]["critico"]) if "disk_usage" in limites else 80.0

        dashboard_predicao = {
            "cpu": montar_bloco_componente(
                dados,
                "cpu_percent",
                "cpu_alert",
                "%",
                "%",
                limite_cpu,
                {
                    "diagnostico": "A regressão linear indica taxa de {taxa}% por ciclo com destaque para <strong>{processo}</strong>.",
                    "impacto": "Risco de lentidão nas requisições SCADA e aumento de latência na operação.",
                    "recomendacao": "Avaliar redistribuição de carga ou manutenção na janela de baixa operação."
                }
            ),
            "ram": montar_bloco_componente(
                dados,
                "memory_percent",
                "memory_alert",
                "%",
                "%",
                limite_ram,
                {
                    "diagnostico": "A regressão linear aponta taxa de {taxa}% por ciclo na memória principal.",
                    "impacto": "Possível contenção de memória ou paginação caso a tendência se eleve.",
                    "recomendacao": "Manter acompanhamento contínuo e revisar consumo de serviços ativos."
                }
            ),
            "disco": montar_bloco_componente(
                dados,
                "disk_usage",
                "disk_alert",
                "%",
                "%",
                limite_disco,
                {
                    "diagnostico": "A regressão linear indica taxa de {taxa}% por ciclo na utilização de disco.",
                    "impacto": "Risco de saturação do volume e impacto na gravação de logs e dados.",
                    "recomendacao": "Planejar limpeza de arquivos antigos ou expansão de armazenamento."
                }
            )
        }

        saida_ouro = {
            "registros": dados,
            "dashboard_predicao": dashboard_predicao
        }

        nome_json = nome_arquivo_local.replace("tratado_", "").replace(".csv", ".json")
        caminho_json = f"/tmp/{nome_json}"

        with open(caminho_json, "w", encoding="utf-8") as arquivo:
            json.dump(saida_ouro, arquivo, indent=4, ensure_ascii=False)

        caminho_s3_ouro = f"ouro/{id_empresa}/{id_servidor}/{nome_json}"
        s3_client.upload_file(caminho_json, bucket, caminho_s3_ouro)

        print(f"[SUCESSO] Camada Ouro gerada e enviada para: {caminho_s3_ouro}")
        return {"statusCode": 200, "body": "Camada Ouro processada com sucesso!"}

    finally:
        cursor.close()
        conexao.close()