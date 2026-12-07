import psutil
from getmac import get_mac_address
import socket
import csv
import time
from datetime import datetime
import platform
import boto3
import subprocess
import re

try:
    import pynvml
    HAS_PYNVML = True
except ImportError:
    HAS_PYNVML = False

s3_client = boto3.client("s3", region_name="us-east-1")

date_time_name = datetime.now().strftime("%Y-%m-%d-%H-%M-%S")


# MAC ADDRESS
def info_machine():
    return {"mac": get_mac_address().lower(), "hostname": socket.gethostname()}


# TOP 5 PROCESSOS (CPU)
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
                processos_ativos.append(
                    {"PID": proc.info["pid"], "Nome": proc.info["name"], "CPU": cpu}
                )

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    processos_ativos.sort(key=lambda proc: proc["CPU"], reverse=True)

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


# TOP 5 PROCESSOS (RAM)
def process_ram_function():
    processos_ram = []

    for proc in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            mem_info = proc.info["memory_info"]
            if mem_info is not None and mem_info.rss > 0:
                ram_gb = bytes_para_gb(mem_info.rss)
                processos_ram.append(
                    {
                        "PID": proc.info["pid"],
                        "Nome": proc.info["name"],
                        "RAM_GB": ram_gb,
                    }
                )
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    processos_ram.sort(key=lambda proc: proc["RAM_GB"], reverse=True)

    top_5_ram = {}

    for i in range(5):
        if i < len(processos_ram):
            top_5_ram[f"processo_ram_{i + 1}"] = (
                f"{processos_ram[i]['Nome']} "
                f"(PID: {processos_ram[i]['PID']}, "
                f"RAM: {processos_ram[i]['RAM_GB']:.2f} GB)"
            )
        else:
            top_5_ram[f"processo_ram_{i + 1}"] = ""

    return top_5_ram


# TUDO SOBRE CPU




def obter_gpu_percent():
    if not HAS_PYNVML:
        return 0.0
    try:
        pynvml.nvmlInit()
        gpu = pynvml.nvmlDeviceGetHandleByIndex(0)
        uso = pynvml.nvmlDeviceGetUtilizationRates(gpu)
        return float(uso.gpu)
    except Exception:
        return 0.0
    finally:
        try:
            pynvml.nvmlShutdown()
        except Exception:
            pass
        
        
def cpu_functions():
    cpu_percent = psutil.cpu_percent(interval=1)

    return {
        "cpu_percent": cpu_percent,
        "cpu_cores": psutil.cpu_count(logical=False),
        "cpu_threads": psutil.cpu_count(logical=True),
        "gpu_percent": obter_gpu_percent(),
    }


# BYTES PARA GB
def bytes_para_gb(value):
    return value / (1024**3)


# TUDO SOBRE MEMÓRIA RAM
def memory_functions():
    memory = psutil.virtual_memory()
    swap = psutil.swap_memory()

    return {
        "memory_total_gb": bytes_para_gb(memory.total), #gb
        "memory_percent": memory.percent, #porcentagem
        "swap_total": bytes_para_gb(swap.total), #gb
        "swap_percent": swap.percent #porcentagem
    }


# TUDO SOBRE DISCO
def disk_functions():
    sistema = platform.system()
    caminho = "/"
    if sistema == "Windows":
        caminho = "C://"

    usage = psutil.disk_usage(caminho)
    io = psutil.disk_io_counters()

    return {
        "disk_usage": usage.percent, #porcentagem
        "disk_total": bytes_para_gb(usage.total), #gb
        "disk_read_time": io.read_time, #milissegundos
        "disk_write_time": io.write_time #milissegundos
    }


# TUDO SOBRE REDE

def network_functions():
  network = psutil.net_io_counters()
  stats = psutil.net_if_stats()

  interfaces_ativas = 0
  velocidade_total = 0

  for name, stat in stats.items():
    if stat.isup:
      interfaces_ativas += 1
      velocidade_total += stat.speed

  latencia_ms = 0.0
  sistema = platform.system()

  try:
    if sistema == "Windows":
      comando = ["ping", "-n", "1", "8.8.8.8"]
      resultado = subprocess.run(
          comando, capture_output=True, text=True, encoding="cp850"
      )
      if resultado.returncode == 0:
        # Aceita tanto 'tempo=' (PT-BR) quanto 'time=' (EN)
        match = re.search(
            r"(?:tempo|time)[=<]([\d]+)\s*ms", resultado.stdout, re.IGNORECASE
        )
        if match:
          latencia_ms = float(match.group(1))
    else:
      comando = ["ping", "-c", "1", "-W", "1", "8.8.8.8"]
      resultado = subprocess.run(comando, capture_output=True, text=True)
      if resultado.returncode == 0:
        match = re.search(r"time=([\d.]+)\s*ms", resultado.stdout)
        if match:
          latencia_ms = float(match.group(1))
  except Exception:
    pass

  return {
      "net_bytes_recv": bytes_para_gb(network.bytes_recv),
      "net_bytes_sent": bytes_para_gb(network.bytes_sent),
      "net_packets_recv": network.packets_recv,
      "net_packets_sent": network.packets_sent,
      "net_errors_in": network.errin,
      "net_errors_out": network.errout,
      "net_drops_in": network.dropin,
      "net_drops_out": network.dropout,
      "net_latency_ms": latencia_ms,
      "net_active_interfaces": interfaces_ativas,
      "net_total_speed_mbps": velocidade_total,
      "net_status": 1 if interfaces_ativas > 0 else 0,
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
    processos_cpu = process_function()
    processos_ram = process_ram_function()
    
    date_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    
    dados = {
        "timestamp": date_time,
        **machine,
        **cpu,
        **memory,
        **disk,
        **network,
        **processos_cpu,
        **processos_ram
    }

        

    with open("./" + date_time_name + ".csv", "a", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=dados.keys(), delimiter=";")

        if csv_file.tell() == 0:
            writer.writeheader()

        writer.writerow(dados)

    time.sleep(60)


nome = date_time_name + ".csv"

s3_client.upload_file(nome, "amzn-datalake-medalion-sentry", "bronze/" + nome)

print("Arquivo enviado para a Bronze:", nome)