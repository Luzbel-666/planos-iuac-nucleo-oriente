import math

zonas = [
    {
        'num': '1',
        'nombre': 'Escalera Principal de Entrada',
        'dims_str': '3.00m x 5.00m',
        'w': 3.00, 'l': 5.00,
        'legend_sup': 15.00,
        'cat': 'Pasillos y Conexiones'
    },
    {
        'num': '2',
        'nombre': 'Pasillo Principal',
        'dims_str': '3.00m x 23.00m',
        'w': 3.00, 'l': 23.00,
        'legend_sup': 69.00,
        'cat': 'Pasillos y Conexiones'
    },
    {
        'num': '3',
        'nombre': 'Oficina Jefatura de Núcleo',
        'dims_str': '2.00m x 2.80m',
        'w': 2.00, 'l': 2.80,
        'legend_sup': 5.60,
        'cat': 'Administración y Servicios'
    },
    {
        'num': '4',
        'nombre': 'Baño de Uso Múltiple',
        'dims_str': '1.90m x 2.80m',
        'w': 1.90, 'l': 2.80,
        'legend_sup': 5.32,
        'cat': 'Administración y Servicios'
    },
    {
        'num': '5',
        'nombre': 'Coordinación Académica',
        'dims_str': '4.50m x 4.00m',
        'w': 4.50, 'l': 4.00,
        'legend_sup': 18.00,
        'cat': 'Administración y Servicios'
    },
    {
        'num': '6',
        'nombre': 'Aula de Clases ALFA',
        'dims_str': '5.80m x 5.00m',
        'w': 5.80, 'l': 5.00,
        'legend_sup': 29.00,
        'cat': 'Aulas de Clases'
    },
    {
        'num': '7',
        'nombre': 'Aula de Clases BRAVO',
        'dims_str': '6.65m x 5.00m',
        'w': 6.65, 'l': 5.00,
        'legend_sup': 33.25,
        'cat': 'Aulas de Clases'
    },
    {
        'num': '8',
        'nombre': 'Aula de Clases CHARLIE',
        'dims_str': '6.40m x 3.60m',
        'w': 6.40, 'l': 3.60,
        'legend_sup': 23.04,
        'cat': 'Aulas de Clases'
    },
    {
        'num': '9',
        'nombre': 'Depósitos 1 y 2',
        'dims_str': '4.30m x 5.40m',
        'w': 4.30, 'l': 5.40,
        'legend_sup': 23.22,
        'cat': 'Administración y Servicios'
    },
    {
        'num': '10',
        'nombre': 'Aula de Clases DELTA',
        'dims_str': '3.70m x 3.95m',
        'w': 3.70, 'l': 3.95,
        'legend_sup': 14.62,
        'cat': 'Aulas de Clases'
    },
    {
        'num': '11',
        'nombre': 'Aula de Clases ECO',
        'dims_str': '4.90m x 5.10m',
        'w': 4.90, 'l': 5.10,
        'legend_sup': 24.99,
        'cat': 'Aulas de Clases'
    },
    {
        'num': '12',
        'nombre': 'Pasillo a Torre Antigua',
        'dims_str': '3.00m x 23.00m',
        'w': 3.00, 'l': 23.00,
        'legend_sup': 69.00,
        'cat': 'Pasillos y Conexiones'
    },
    {
        'num': '13',
        'nombre': 'Área de Descanso 1',
        'dims_str': '3.20m x 6.55m',
        'w': 3.20, 'l': 6.55,
        'legend_sup': 20.96,
        'cat': 'Áreas de Descanso'
    },
    {
        'num': '14',
        'nombre': 'Área de Descanso 2',
        'dims_str': '14.10m x 2.00m',
        'w': 14.10, 'l': 2.00,
        'legend_sup': 28.20,
        'cat': 'Áreas de Descanso'
    }
]

print(f"{'NUM':<4} | {'NOMBRE':<28} | {'DIMENSIONES':<15} | {'PRODUCTO WxL':<14} | {'SUP REPORTADA':<14} | {'ESTADO':<10}")
print("-" * 95)
cats = {}
total_exact = 0.0
total_legend = 0.0

for z in zonas:
    calc = z['w'] * z['l']
    diff = abs(calc - z['legend_sup'])
    status = "EXACTO" if diff < 0.005 else f"DIF: {diff:+.3f}"
    total_exact += calc
    total_legend += z['legend_sup']
    c = z['cat']
    if c not in cats:
        cats[c] = [0.0, 0.0]
    cats[c][0] += calc
    cats[c][1] += z['legend_sup']
    print(f"{z['num']:<4} | {z['nombre']:<28} | {z['dims_str']:<15} | {calc:10.4f} m²   | {z['legend_sup']:10.2f} m²   | {status}")

print("=" * 95)
print(f"TOTAL GENERAL: Exacto (Suma WxL) = {total_exact:.4f} m² | Reportado = {total_legend:.2f} m²")
print("\nRESUMEN POR CATEGORÍAS:")
for cat, (c_exact, c_leg) in cats.items():
    print(f"  - {cat:<28}: Calculado = {c_exact:7.3f} m² | Reportado = {c_leg:7.2f} m²")
