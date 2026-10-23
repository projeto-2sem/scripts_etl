import psutil
from getmac import get_mac_address
import socket
import csv
import time
from datetime import datetime
import platform
import boto3

s3_client = boto3.client("s3", region_name="us-east-1")

date_time_name = datetime.now().strftime("%Y-%m-%d-%H-%M-%S")


# MAC ADDRESS
def info_machine():
    return {
        "mac": get_mac_address(),
        "hostname": socket.gethostname()
    }


# TOP 5 PROCESSOS
def process_function():
    processos_ativos = []

    for proc in psutil.process_iter(["pid", "name"]):
        try:
            proc.cpu_percent()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    time.sleep(0.1)

    for proc in psutil.process_iter(["pid", "name"]):
        try:
            cpu = proc.cpu_percent()

            if cpu > 0.0:
                processos_ativos.append({
                    "PID": proc.info["pid"],
                    "Nome": proc.info["name"],
                    "CPU": cpu
                })

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    processos_ativos.sort(
        key=lambda proc: proc["CPU"],
        reverse=True
    )

    top_5 = {}

    for i in range(5):
        if i < len(processos_ativos):
            top_5[f"processo_{i + 1}"] = (
                f"{processos_ativos[i]['Nome']} "
                f"(PID: {processos_ativos[i]['PID']}, "
                f"CPU: {processos_ativos[i]['CPU']}%)"
            )
        else:
            top_5[f"processo_{i + 1}"] = ""

    return top_5


# TUDO SOBRE CPU
def cpu_functions():
    cpu_percent = psutil.cpu_percent(interval=1)
    cpu_time = psutil.cpu_times()

    return {
        "cpu_percent": cpu_percent,
        # "cpu_user": cpu_time.user,
        # "cpu_system": cpu_time.system,
        # "cpu_idle": cpu_time.idle,

        # CONTAS DA CPU
        "cpu_cores": psutil.cpu_count(logical=False),
        "cpu_threads": psutil.cpu_count(logical=True)
    }


# BYTES PARA GB
def bytes_para_gb(value):
    return value / (1024 ** 3)


# TUDO SOBRE MEMÓRIA RAM
def memory_functions():
    memory = psutil.virtual_memory()
    # swap = psutil.swap_memory()

    return {
        "memory_total_gb": bytes_para_gb(memory.total),
        # "memory_available": bytes_para_gb(memory.available),
        # "memory_used": bytes_para_gb(memory.used),
        "memory_percent": memory.percent,

        # MEMÓRIA SWAP
        # "swap_used": bytes_para_gb(swap.used),
        # "swap_percent": swap.percent
    }


# TUDO SOBRE DISCO
def disk_functions():
    sistema = platform.system()
    caminho = "/"
    if(sistema == "Windows"):
        caminho = "C://"
    
    
    disk = psutil.disk_io_counters()
    usage = psutil.disk_usage(caminho)
    
    return {
        # "disk_write_time": disk.write_time,
        # "disk_read_time": disk.read_time,
        # "disk_read_bytes": bytes_para_gb(disk.read_bytes),
        # "disk_write_bytes": bytes_para_gb(disk.write_bytes),
        # "disk_read_count": disk.read_count,
        # "disk_write_count": disk.write_count,
        "disk_usage": usage.percent
    }


# TUDO SOBRE REDE
def network_functions():
    network = psutil.net_io_counters()

    return {
        "net_bytes_recv": bytes_para_gb(network.bytes_recv),
        "net_bytes_sent": bytes_para_gb(network.bytes_sent),

        # ERROS DE REDE
        # "net_errors_in": network.errin,
        # "net_errors_out": network.errout,

        # PACOTES DESCARTADOS
        "net_drops_in": network.dropin,
        "net_drops_out": network.dropout
    }


machine = info_machine()

print(f"""
BEM VINDO AO SENTRY, SEU MELHOR MONITORAMENTO DO SISTEMA SCADA

INFORMAÇÕES DO COMPUTADOR
mac: {machine["mac"]}
hostname: {machine["hostname"]}
""")


for i in range(10):
    cpu = cpu_functions()
    memory = memory_functions()
    disk = disk_functions()
    network = network_functions()
    processos = process_function()

    date_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # JUNTANDO OS DICIONÁRIOS
    dados = {
        "timestamp": date_time,
        **machine,
        **cpu,
        **memory,
        **disk,
        **network,
        **processos
    }

    with open("./" + date_time_name + ".csv", "a", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=dados.keys(),
            delimiter=";"
        )

        if csv_file.tell() == 0:
            writer.writeheader()

        writer.writerow(dados)

    time.sleep(60)


nome = date_time_name + ".csv"

s3_client.upload_file(
    nome,
    "amzn-datalake-medalion-sentry",
    "bronze/" + nome
)

print("Arquivo enviado para a Bronze:", nome)