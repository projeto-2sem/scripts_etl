import csv
from datetime import datetime


def validar_data(valor):
    try:
        datetime.strptime(valor, '%Y-%m-%d %H:%M:%S')
        return True
    except ValueError:
        return False


def validar_mac(valor):
    grupos = valor.split(":")

    if len(grupos) == 6:
        return True

    return False


def validar_valor(valor):
    if valor.strip() == '' or valor.strip().lower() == 'null':
        return True

    try:
        float(valor)
        return True
    except ValueError:
        return False


with open('./teste.csv', 'r', encoding='utf-8') as arquivo:
    leitor = csv.reader(arquivo, delimiter=';')

    cabecalho = next(leitor)

    for linha in leitor:

        if validar_data(linha[0]) == False:
            continue

        if validar_mac(linha[1]) == False:
            continue

        for valor in linha[3:]:
            if validar_valor(valor) == False:
                break
        else:
            print(linha)