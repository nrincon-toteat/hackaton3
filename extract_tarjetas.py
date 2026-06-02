#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extrae transacciones de los estados de cuenta (PDF) a un CSV."""
import pdfplumber, glob, os, re, csv, sys

SRC = sys.argv[1] if len(sys.argv) > 1 else '/root/.claude/uploads/496ccd1b-4318-4928-a808-7a1eb79113e3'
OUT = sys.argv[2] if len(sys.argv) > 2 else '/home/user/hackaton3/transacciones.csv'

# Ciudades de mas de una palabra que aparecen en los estados internacionales
MULTI_CIUDAD = ['DUBLIN 2', 'DUBLIN 1', 'SAN JUAN', 'N8N CLOUD1']

def info_cabecera(text):
    titular = re.search(r'Nombre del Titular\s+(.+)', text)
    tarjeta = re.search(r'XXXXXX-XXXXXX-(\d+)', text)
    tipo = 'Internacional' if 'Internacional' in text else 'Nacional'
    return (titular.group(1).strip() if titular else '',
            tarjeta.group(1) if tarjeta else '',
            tipo)

def parse_internacional(text, titular, tarjeta):
    rows = []
    for line in text.splitlines():
        line = line.strip()
        # Transaccion con numero de referencia: ref fecha desc... PAIS monto_origen monto_usd
        m = re.match(r'^(\d{15,})\s+(\d{2}/\d{2}/\d{2})\s+(.+?)\s+([A-Z]{2})\s+([\d.,]+)\s+([\d.,]+)$', line)
        if m:
            ref, fecha, mid, pais, m_orig, m_usd = m.groups()
            desc, ciudad = split_desc_ciudad(mid)
            lugar = ', '.join([x for x in (ciudad, pais) if x])
            rows.append([titular, tarjeta, 'Internacional', fecha, lugar, desc, m_usd, 'USD'])
            continue
        # Pagos / abonos: fecha desc... PAIS monto monto
        m = re.match(r'^(\d{2}/\d{2}/\d{2})\s+(.+?)\s+([A-Z]{2})\s+(-?[\d.,]+)\s+(-?[\d.,]+)$', line)
        if m:
            fecha, desc, pais, m_orig, m_usd = m.groups()
            rows.append([titular, tarjeta, 'Internacional', fecha, pais, desc.strip(), m_usd, 'USD'])
    return rows

def split_desc_ciudad(mid):
    mid = mid.strip()
    for c in MULTI_CIUDAD:
        if mid.endswith(' ' + c):
            return mid[:-len(c)].strip(), c
    toks = mid.split()
    if len(toks) == 1:
        return toks[0], ''
    return ' '.join(toks[:-1]), toks[-1]

# Lugares conocidos en los estados nacionales (el layout del PDF a veces los
# corta o los pega al final de la descripcion)
LUGARES_NAC = ['LAS CONDES', 'SANTIAGO']

def normaliza_lugar_nacional(lugar, desc):
    # Combina prefijo de lugar + descripcion para detectar el lugar real
    combinado = (re.sub(r'\d', '', lugar) + ' ' + desc).strip()
    comp = combinado.replace(' ', '')
    for lug in LUGARES_NAC:
        if comp.endswith(lug.replace(' ', '')):
            # Quita el lugar (con o sin espacios) del final de la descripcion
            d = desc
            for variante in (lug, lug.replace(' ', '')):
                d = re.sub(re.escape(variante) + r'$', '', d).strip()
            # tambien limpia restos de codigo numerico al final (ej "MOVISTAR 11001")
            d = re.sub(r'\s+\d+$', '', d).strip()
            return lug, d
    return lugar, desc

def parse_nacional(text, titular, tarjeta):
    rows = []
    for line in text.splitlines():
        line = line.strip()
        # Linea de operacion termina en: <monto_op> <monto_total> NN/NN <valor_cuota>
        m = re.search(r'(-?[\d.,]+)\s+(-?[\d.,]+)\s+(\d{2}/\d{2})\s+(-?[\d.,]+)$', line)
        if not m:
            continue
        monto_op = m.group(1)
        head = line[:m.start()].strip()
        # Buscar fecha dd/mm/yy
        fm = re.search(r'(\d{2}/\d{2}/\d{2})', head)
        if not fm:
            continue
        fecha = fm.group(1)
        lugar = head[:fm.start()].strip()
        resto = head[fm.end():].strip()
        # resto = <codigo referencia> <descripcion (puede traer lugar pegado)>
        rtoks = resto.split()
        codigo = ''
        if rtoks and re.fullmatch(r'\d+', rtoks[0]):
            codigo = rtoks[0]
            desc = ' '.join(rtoks[1:])
        else:
            desc = resto
        lugar, desc = normaliza_lugar_nacional(lugar, desc)
        rows.append([titular, tarjeta, 'Nacional', fecha, lugar, desc, monto_op, 'CLP'])
    return rows

def main():
    all_rows = []
    for f in sorted(glob.glob(os.path.join(SRC, '*.pdf'))):
        with pdfplumber.open(f) as pdf:
            text = '\n'.join((p.extract_text() or '') for p in pdf.pages)
        titular, tarjeta, tipo = info_cabecera(text)
        if tipo == 'Internacional':
            rows = parse_internacional(text, titular, tarjeta)
        else:
            rows = parse_nacional(text, titular, tarjeta)
        print(f'{os.path.basename(f)} -> {len(rows)} transacciones ({tipo})')
        all_rows.extend(rows)
    with open(OUT, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh)
        w.writerow(['titular', 'tarjeta', 'tipo', 'fecha_operacion',
                    'lugar_operacion', 'descripcion', 'monto', 'moneda'])
        w.writerows(all_rows)
    print(f'\nTotal: {len(all_rows)} filas -> {OUT}')

if __name__ == '__main__':
    main()
