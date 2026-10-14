import psutil
from getmac import get_mac_address
import socket
import csv
import time
from datetime import datetime

import boto3
s3_client = boto3.client("s3", region_name="us-east-1")

date_time_name = datetime.now().strftime("%Y-%m-%d-%H-%M-%S")

# MAC ADRESS
def info_machine():
    return{
    "mac": get_mac_address(),
    "hostname": socket.gethostname()
}

# def process_function():
#     processos_ativos = []
#     for proc in psutil.process_iter(['pid', 'name']):
#         try:
#             proc.cpu_percent()
#         except (psutil.NoSuchProcess, psutil.AccessDenied):
#             pass

#     time.sleep(0.1)

#     for proc in psutil.process_iter(['pid', 'name']):
#         try:
#             cpu = proc.cpu_percent()
#             if cpu > 0.0:
#                 processos_ativos.append({"PID": proc.info['pid'], "Nome": proc.info['name'], "CPU": cpu})
#         except (psutil.NoSuchProcess, psutil.AccessDenied):
#             pass

#     return processos_ativos

# TUDO SOBRE CPU 
def cpu_functions():
    # PORCENTAGEM CPU

    # TEMPO DA CPU
    cpu_percent = psutil.cpu_percent(interval=1)
    cpu_time = psutil.cpu_times()
    
    return { 
    "cpu_percent": cpu_percent,
    "cpu_user": cpu_time.user,
    "cpu_system": cpu_time.system,
    "cpu_idle": cpu_time.idle, # tempo ocioso / sem fazer nada

    # funções linux
    #"cpu_nice": cpu_time.nice, # tarfa de nível baixo
    #"cpu_iowait": cpu_time.iowait, # tempo de aguardo de uma operação de entrada e saída
    #"cpu_irq": cpu_time.irq, # interrupt quest, quando um hardware chama a cpu
    #"cpu_softirq": cpu_time.softirq, # interrupção de software, precido com o de cima, mas nivel software


    # CONTAS DA CPU
    "cpu_cores" : psutil.cpu_count(logical=False),
    "cpu_threads": psutil.cpu_count(logical=True)
    }

# MÉDIA DE NÚCLEOS POR 1 MIN 10 MIN 15 MIN
# função linux para indicar a quantidade média de trabalho/processos aguardando ou utilizando CPU
#def loadavg_function():
#    loadavg = psutil.getloadavg()
 #   return{
  #     "loadavg_1min": loadavg[0],
   #     "loadavg_5min": loadavg[1],
    #    "loadavg_15min": loadavg[2]
    #}

# BYTES PARA GB
def bytes_para_gb(value):
    return value / (1024 ** 3)

# TUDO SOBRE MEMÓRIA RAM
def memory_functions():
    # USO DA MEMÓRIA
    memory = psutil.virtual_memory()
    swap = psutil.swap_memory()

    return {
    "memory_total_gb": bytes_para_gb(memory.total),
    "memory_available": bytes_para_gb(memory.available),
    "memory_used": bytes_para_gb(memory.used),
    "memory_percent": memory.percent,
    # TUDO SOBRE MEMÓRIA SWAP
    # MEMÓRIA SWAP EM USO
    "swap_used": bytes_para_gb(swap.used),
    "swap_percent": swap.percent
    }



# TUDO SOBRE DISCO
def disk_functions():
    # DESEMPENHO DO DISCO
    disk = psutil.disk_io_counters()

    return{
    "disk_write_time": disk.write_time,
    "disk_read_time": disk.read_time,
    "disk_read_bytes": bytes_para_gb(disk.read_bytes),
    "disk_write_bytes": bytes_para_gb(disk.write_bytes),
    "disk_read_count": disk.read_count,
    "disk_write_count": disk.write_count
    }
    

# TUDO SOBRE REDE
def network_functions():
    # Recebimento e envio de bytes na rede
    network = psutil.net_io_counters()

    return{
    "net_bytes_recv": bytes_para_gb(network.bytes_recv),
    "net_bytes_sent": bytes_para_gb(network.bytes_sent),
    # Erros de informações saindo e chegando
    "net_errors_in": network.errin,
    "net_errors_out": network.errout,
     # Informações que foram dropadas (descartadas) na rede na entrada e saída
    "net_drops_in": network.dropin,
    "net_drops_out": network.dropout
    }
    
    

# temperatura, apenas no linux
#def temperature_measure():
 #   return psutil.sensors_temperatures()

machine = info_machine()
print(f"""
BEM VINDO AO SENTRY, SEU MELHOR MONITORAMENTO DO SISTEMA SCADA

INFORMAÇÕES DO COMPUTADOR
mac: {machine["mac"]}
hostname: {machine["hostname"]}""")

for i in range(10):
#loadavg = loadavg_function()
    cpu = cpu_functions()
    memory = memory_functions()
    disk = disk_functions()
    network = network_functions()
    #temperature = temperature_measure()
    # processos = process_function()
    
    date_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

# ** significa dicionary unpacking, para juntar os dicionários
    dados = {
        "timestamp": date_time,
        **machine,
        **cpu,
        **memory,
        **disk,
        **network
    }

    # dados_processos = []
    # for i in range(len(processos)):
    #     dados_processos += [{
    #         "timestamp": date_time,
    #         "PID": processos[i]["PID"],
    #         "Nome": processos[i]["Nome"],
    #         "CPU": processos[i]["CPU"]
    #     }]

    with open ("./"+date_time_name+".csv", "a", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=dados.keys(),
            delimiter=";"
        )

        if csv_file.tell() == 0:
            writer.writeheader()


        writer.writerow(dados)


    # with open ("./relatorio_monitoramento_processos.csv", "a", newline="") as csv_file:
    #         writer = csv.DictWriter(
    #             csv_file,
    #             fieldnames= ["timestamp", "PID", "Nome", "CPU"],
    #             delimiter=";"
    #         )
    
    #         if csv_file.tell() == 0:
    #             writer.writeheader()
    
    
    #         writer.writerows(dados_processos)
    
    time.sleep(60)
    
nome = date_time_name + ".csv"
s3_client.upload_file(
    nome,
    "amzn-datalake-medalion-sentry",
    "bronze/" + nome
)
    
