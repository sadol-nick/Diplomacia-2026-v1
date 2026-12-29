"""Gera as tabelas do mapa (mapa/*.csv) a partir da planilha de adjacências v5.

Uso: python ferramentas/exportar_mapa.py caminho/Diplomacia_v5_Adjacencias_e_Verificador.xlsx
Só é preciso rodar de novo se o mapa for redesenhado; depois disso, as tabelas
CSV passam a ser a fonte oficial e podem ser editadas à mão.
"""
import csv, sys, os
import openpyxl

xlsx = sys.argv[1]
out = os.path.join(os.path.dirname(__file__), '..', 'mapa')
wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)

GRUPO = {}
for g, ab in {
    'Ilhas Britânicas': 'Lon Ham Sta Cor Wal Yor Sco Lei Mun Con',
    'França': 'Ile Pon Nor Aqu Per Poi Fla Chm Bre Anj Orl Bou Nev Lim Auv Cis Gas Tou Sep Pro Ber',
    'Ibéria': 'Por Ale Alg Ara Cat Gal Ast Leo Nav Cas Bad Tol LaM Val Mur Crb Sev Gra Mal',
    'África': 'Fas Sla Tan Mar Tal Alj Bij Alq',
    'Mediterrâneo': 'Mai Sar'}.items():
    for a in ab.split():
        GRUPO[a] = g

feudos = list(wb['Feudos'].iter_rows(min_row=2, values_only=True))
sig = {f[0]: f[1] for f in feudos}
with open(os.path.join(out, 'feudos.csv'), 'w', newline='', encoding='utf-8') as fh:
    w = csv.writer(fh)
    w.writerow(['sigla', 'nome', 'grupo', 'reino_origem', 'territorios', 'castelo'])
    for f in feudos:
        w.writerow([f[1], f[0], GRUPO[f[1]], '' if f[2] in (None, 'neutro') else f[2], f[3], f[4]])

regs = list(wb['Regiões'].iter_rows(min_row=2, values_only=True))
with open(os.path.join(out, 'territorios.csv'), 'w', newline='', encoding='utf-8') as fh:
    w = csv.writer(fh)
    w.writerow(['codigo', 'feudo', 'numero', 'castelo', 'costeiro'])
    for r in regs:
        if r[2] != 'Terra':
            continue
        w.writerow([r[0], sig[r[4]], int(r[0][len(sig[r[4]]):]), r[6], r[3]])
with open(os.path.join(out, 'mares.csv'), 'w', newline='', encoding='utf-8') as fh:
    w = csv.writer(fh)
    w.writerow(['sigla', 'nome'])
    for r in regs:
        if r[2] != 'Terra':
            w.writerow([r[0], r[1]])
with open(os.path.join(out, 'adjacencias.csv'), 'w', newline='', encoding='utf-8') as fh:
    w = csv.writer(fh)
    w.writerow(['origem', 'destino', 'exercito', 'nau', 'tipo'])
    for r in wb['Adjacências'].iter_rows(min_row=2, values_only=True):
        if r[0]:
            w.writerow([r[0], r[1], r[2], r[3], r[4]])
print('tabelas do mapa geradas em', os.path.abspath(out))
