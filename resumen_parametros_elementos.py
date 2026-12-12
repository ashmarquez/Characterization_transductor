"""
Parámetros por elemento de un transductor
=========================================
Lee todos los CSV de una carpeta (un CSV por elemento, generados por
caracterizacion_piezo.py) y, para cada elemento, calcula:

    - fr    : resonancia serie (mínimo de |Z| en la ventana VENTANA_FR_KHZ)
    - fa    : antirresonancia (máximo de |Z| entre fr y LIMITE_FA_KHZ)
    - k_eff : sqrt(1 - (fr/fa)^2)
    - Zmin, Zmax : |Z| en la fr y en la fa propias de cada elemento
    - |Z| a la frecuencia de trabajo (interpolada entre los dos puntos vecinos)
    - |Z| a 150 y 500 kHz, lejos de la resonancia (referencia de la capacidad)

Después resume cada magnitud para todo el transductor (media, desviación
estándar, mediana, mínimo y máximo), guarda una tabla por elemento en CSV y
una gráfica con fr, fa y |Z| de trabajo de cada elemento, y la curva media de
impedancia y desfase (banda ±1σ) con fr y fa marcadas como en la tabla.
La impedancia usa la misma fórmula escalar que graficar_caracterizacion.py.
"""

import csv
import glob
import math
import os
import statistics

import matplotlib.pyplot as plt

RESISTENCIA = 1000.0              # series resistor (ohm)
FREQ_TRABAJO_KHZ = 268.555        # working frequency of the control unit (kHz)
VENTANA_FR_KHZ = (200.0, 300.0)   # search window for fr (kHz)
LIMITE_FA_KHZ = 380.0             # upper limit for fa, stays below the secondary mode (kHz)


def leer_csv(ruta_csv: str):
    """Return frequencies (kHz), |Z| (ohm) and phase (deg) of one element."""
    frecuencias, impedancias, desfases = [], [], []
    with open(ruta_csv, "r", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            vpp_gen = float(fila["vpp_generador_V"])
            vpp_med = float(fila["vpp_medida_V"])
            frecuencias.append(float(fila["frecuencia_kHz"]))
            desfases.append(float(fila["desfase_deg"]))
            # Scalar estimate, same formula as the plotting scripts
            z = RESISTENCIA * (vpp_gen - vpp_med) / vpp_med if vpp_med > 0 else float("nan")
            impedancias.append(z)
    return frecuencias, impedancias, desfases


def interpolar(frecuencias, valores, f0):
    """Linear interpolation of 'valores' at f0, using the two bracketing points."""
    for i in range(len(frecuencias) - 1):
        f1, f2 = frecuencias[i], frecuencias[i + 1]
        if f1 <= f0 <= f2 and f2 > f1:
            return valores[i] + (valores[i + 1] - valores[i]) * (f0 - f1) / (f2 - f1)
    return float("nan")


def extraer_parametros(frecuencias, impedancias):
    """Return fr, fa, k_eff and |Z| at the working frequency, plus a warning text."""
    # fr: minimum of |Z| inside the window
    ventana = [i for i, f in enumerate(frecuencias)
               if VENTANA_FR_KHZ[0] <= f <= VENTANA_FR_KHZ[1] and not math.isnan(impedancias[i])]
    if not ventana:
        return None
    i_fr = min(ventana, key=lambda i: impedancias[i])

    # fa: maximum of |Z| above fr and below the secondary mode
    arriba = [i for i, f in enumerate(frecuencias)
              if frecuencias[i_fr] < f <= LIMITE_FA_KHZ and not math.isnan(impedancias[i])]
    if not arriba:
        return None
    i_fa = max(arriba, key=lambda i: impedancias[i])

    fr, fa = frecuencias[i_fr], frecuencias[i_fa]
    k_eff = math.sqrt(1 - (fr / fa) ** 2) if fa > fr else float("nan")

    # Warn if an extreme lies on the edge of its search range (no clear peak or valley)
    aviso = ""
    if fr in (VENTANA_FR_KHZ[0], VENTANA_FR_KHZ[1]) or fa == LIMITE_FA_KHZ or fa == frecuencias[i_fr] + 1:
        aviso = "revisar"

    return {
        "fr_kHz": fr,
        "fa_kHz": fa,
        "k_eff": k_eff,
        "zmin_ohm": impedancias[i_fr],   # |Z| at the element's own fr
        "zmax_ohm": impedancias[i_fa],   # |Z| at the element's own fa
        "z_trabajo_ohm": interpolar(frecuencias, impedancias, FREQ_TRABAJO_KHZ),
        "z_150_ohm": interpolar(frecuencias, impedancias, 150.0),   # far below resonance
        "z_500_ohm": interpolar(frecuencias, impedancias, 500.0),   # far above resonance
        "aviso": aviso,
    }


def id_elemento(ruta_csv: str) -> str:
    """Element id from the file name, e.g. caracterizacion_agua_5_20261001_101010.csv -> agua_5.
    Drops the leading 'caracterizacion' and the trailing date (8 digits) and time (6 digits)."""
    partes = os.path.basename(ruta_csv).rsplit(".", 1)[0].split("_")
    if partes and partes[0] == "caracterizacion":
        partes = partes[1:]
    while partes and partes[-1].isdigit() and len(partes[-1]) in (6, 8):
        partes = partes[:-1]
    return "_".join(partes) if partes else os.path.basename(ruta_csv)


def clave_orden(identificador: str):
    """Natural sort: numeric ids first by value, then the rest alphabetically."""
    digitos = "".join(c for c in identificador if c.isdigit())
    return (int(digitos) if digitos else 10**6, identificador)


def formato(valor: float, decimales: int) -> str:
    """Number with decimal comma, ready to paste into the thesis."""
    return f"{valor:.{decimales}f}".replace(".", ",")


def procesar_carpeta(carpeta: str):
    elementos = {}
    archivos = {}
    curvas = {}   # full curves of each element, for the mean-curve figure
    for ruta in sorted(glob.glob(os.path.join(carpeta, "*.csv"))):
        try:
            frecuencias, impedancias, desfases = leer_csv(ruta)
        except (KeyError, ValueError):
            print(f"⚠️  Se omite {os.path.basename(ruta)} (no tiene el formato de caracterización)")
            continue
        parametros = extraer_parametros(frecuencias, impedancias)
        if parametros is None:
            print(f"⚠️  Se omite {os.path.basename(ruta)} (sin datos válidos en las ventanas)")
            continue
        ident = id_elemento(ruta)
        if ident in elementos:
            print(f"⚠️  Id '{ident}' repetido en {os.path.basename(archivos[ident])} y "
                  f"{os.path.basename(ruta)}: se usa el segundo")
        elementos[ident] = parametros
        archivos[ident] = ruta
        curvas[ident] = (frecuencias, impedancias, desfases)
    return elementos, curvas


def resumir(elementos: dict):
    magnitudes = [("fr (kHz)", "fr_kHz", 1), ("fa (kHz)", "fa_kHz", 1),
                  ("k_eff", "k_eff", 2), ("Zmin (Ω)", "zmin_ohm", 0),
                  ("Zmax (Ω)", "zmax_ohm", 0), ("|Z| a 268,6 kHz (Ω)", "z_trabajo_ohm", 0),
                  ("|Z| a 150 kHz (Ω)", "z_150_ohm", 0), ("|Z| a 500 kHz (Ω)", "z_500_ohm", 0)]
    print(f"\nElementos analizados: {len(elementos)}")
    print(f"{'Magnitud':<22}{'media ± σ':<18}{'mediana':<10}{'mín – máx'}")
    for nombre, clave, dec in magnitudes:
        valores = [e[clave] for e in elementos.values() if not math.isnan(e[clave])]
        media = statistics.mean(valores)
        sigma = statistics.stdev(valores) if len(valores) > 1 else 0.0
        print(f"{nombre:<22}{formato(media, dec) + ' ± ' + formato(sigma, dec):<18}"
              f"{formato(statistics.median(valores), dec):<10}"
              f"{formato(min(valores), dec)} – {formato(max(valores), dec)}")
    por_encima = sum(1 for e in elementos.values() if e["fr_kHz"] > FREQ_TRABAJO_KHZ)
    print(f"\nElementos con fr por encima de {formato(FREQ_TRABAJO_KHZ, 1)} kHz: "
          f"{por_encima} de {len(elementos)}")
    marcados = [i for i, e in elementos.items() if e["aviso"]]
    if marcados:
        print(f"\n⚠️  Elementos con un extremo en el borde de la ventana: {', '.join(marcados)}")


def guardar_tabla(elementos: dict, carpeta: str):
    salida = os.path.join(carpeta, "caracterizacion_transductor")
    os.makedirs(salida, exist_ok=True)
    ruta = os.path.join(salida, os.path.basename(os.path.normpath(carpeta)) + "_parametros_elementos.csv")
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f)
        escritor.writerow(["elemento", "fr_kHz", "fa_kHz", "k_eff", "zmin_ohm", "zmax_ohm",
                               "z_268.6kHz_ohm", "z_150kHz_ohm", "z_500kHz_ohm", "aviso"])
        for ident in sorted(elementos, key=clave_orden):
            e = elementos[ident]
            escritor.writerow([ident, e["fr_kHz"], e["fa_kHz"], round(e["k_eff"], 4),
                               round(e["zmin_ohm"], 1), round(e["zmax_ohm"], 1),
                               round(e["z_trabajo_ohm"], 1), round(e["z_150_ohm"], 1),
                               round(e["z_500_ohm"], 1), e["aviso"]])
    print(f"💾 Tabla por elemento guardada en: {ruta}")


def graficar_dispersion(elementos: dict, carpeta: str):
    """Per-element plot: fr and fa (top) and |Z| at the working frequency (bottom)."""
    ids = sorted(elementos, key=clave_orden)
    x = range(len(ids))
    fr = [elementos[i]["fr_kHz"] for i in ids]
    fa = [elementos[i]["fa_kHz"] for i in ids]
    z = [elementos[i]["z_trabajo_ohm"] for i in ids]

    fig, (ax_f, ax_z) = plt.subplots(2, 1, figsize=(10, 7), sharex=True)

    ax_f.plot(x, fr, "o-", color="tab:blue", label="fr")
    ax_f.plot(x, fa, "s-", color="tab:red", label="fa")
    ax_f.axhline(FREQ_TRABAJO_KHZ, color="gray", linestyle="--", linewidth=0.9,
                 label=f"{FREQ_TRABAJO_KHZ:.1f} kHz")
    ax_f.set_ylabel("Frecuencia (kHz)")
    ax_f.grid(True, linestyle="--", linewidth=0.5, alpha=0.4)
    ax_f.legend(loc="center right")

    ax_z.plot(x, z, "o-", color="tab:green")
    ax_z.set_ylabel(f"|Z| a {FREQ_TRABAJO_KHZ:.1f} kHz (Ω)")
    ax_z.set_xlabel("Elemento")
    ax_z.set_xticks(list(x))
    ax_z.set_xticklabels(ids, rotation=90, fontsize=8)
    ax_z.grid(True, linestyle="--", linewidth=0.5, alpha=0.4)

    fig.tight_layout()
    salida = os.path.join(carpeta, "caracterizacion_transductor")
    os.makedirs(salida, exist_ok=True)
    ruta = os.path.join(salida, os.path.basename(os.path.normpath(carpeta)) + "_dispersion_elementos.png")
    fig.savefig(ruta, dpi=150)
    print(f"💾 Gráfica guardada en: {ruta}")
    plt.show(block=False)
    plt.pause(0.5)


def titulo_figura(carpeta: str) -> str:
    """Figure title from the folder name: side (left/right) and medium (air/water)."""
    nombre = os.path.basename(os.path.normpath(carpeta)).lower()
    lado = "Izquierdo" if "left" in nombre else "Derecho" if "right" in nombre else None
    medio = "agua" if "agua" in nombre else "aire"
    base = "Impedancia y desfase (promedio ± desv. estándar) - Caracterización de Transductor"
    if lado is None:
        return f"{base}: {os.path.basename(os.path.normpath(carpeta))}"
    return f"{base}: {lado} ({medio})"


def graficar_curva_media(elementos: dict, curvas: dict, carpeta: str):
    """Mean |Z| and phase of all elements (band = ±1σ). The vertical lines are the mean
    fr and fa of the per-element table, so the figure matches the table."""
    por_frecuencia = {}
    for frecuencias, impedancias, desfases in curvas.values():
        for f, z, d in zip(frecuencias, impedancias, desfases):
            if not math.isnan(z):
                z_lista, d_lista = por_frecuencia.setdefault(round(f, 3), ([], []))
                z_lista.append(z)
                d_lista.append(d)

    def media_std(valores):
        return statistics.mean(valores), (statistics.stdev(valores) if len(valores) > 1 else 0.0)

    freqs = sorted(por_frecuencia)
    z_med = [media_std(por_frecuencia[f][0])[0] / 1000 for f in freqs]   # kOhm
    z_std = [media_std(por_frecuencia[f][0])[1] / 1000 for f in freqs]
    d_med = [media_std(por_frecuencia[f][1])[0] for f in freqs]
    d_std = [media_std(por_frecuencia[f][1])[1] for f in freqs]

    fr_media = statistics.mean(e["fr_kHz"] for e in elementos.values())
    fa_media = statistics.mean(e["fa_kHz"] for e in elementos.values())

    fig, ax_z = plt.subplots(figsize=(10, 6))
    ax_z.plot(freqs, z_med, color="tab:blue", label="Impedancia (promedio)")
    ax_z.fill_between(freqs, [m - s for m, s in zip(z_med, z_std)],
                      [m + s for m, s in zip(z_med, z_std)], color="tab:blue", alpha=0.25)
    ax_z.set_xlabel("Frecuencia (kHz)")
    ax_z.set_ylabel("Impedancia (kΩ)", color="tab:blue")
    ax_z.tick_params(axis="y", labelcolor="tab:blue")
    ax_z.grid(True, linestyle="--", linewidth=0.5, alpha=0.4)

    ax_d = ax_z.twinx()
    ax_d.plot(freqs, d_med, color="tab:red", label="Desfase (promedio)")
    ax_d.fill_between(freqs, [m - s for m, s in zip(d_med, d_std)],
                      [m + s for m, s in zip(d_med, d_std)], color="tab:red", alpha=0.25)
    ax_d.axhline(0, color="gray", linewidth=0.8, zorder=1)
    ax_d.set_ylabel("Desfase (°)", color="tab:red")
    ax_d.tick_params(axis="y", labelcolor="tab:red")

    marcas = [(fr_media, "fr", "black", (5, -12)), (fa_media, "fa", "black", (5, 5))]
    for f, etiqueta, color, desplazamiento in marcas:
        i = min(range(len(freqs)), key=lambda k: abs(freqs[k] - f))
        ax_z.axvline(f, color=color, linestyle=":", alpha=0.8)
        ax_z.annotate(f"{etiqueta} = {f:.1f} kHz", xy=(f, z_med[i]), xytext=desplazamiento,
                      textcoords="offset points", color=color, fontsize=8)

    lineas = ax_z.get_lines()[:1] + ax_d.get_lines()[:1]
    ax_z.legend(lineas, [l.get_label() for l in lineas], loc="upper right")
    ax_z.set_title(titulo_figura(carpeta))
    fig.tight_layout()

    salida = os.path.join(carpeta, "caracterizacion_transductor")
    os.makedirs(salida, exist_ok=True)
    ruta = os.path.join(salida, os.path.basename(os.path.normpath(carpeta)) + "_impedancia_desfase_media.png")
    fig.savefig(ruta, dpi=150)
    print(f"💾 Curva media guardada en: {ruta}")
    plt.show(block=False)
    plt.pause(0.5)


def elegir_carpeta() -> str:
    """Let the user pick a folder of the current directory by number, or type a path."""
    while True:
        carpetas = sorted(
            d for d in os.listdir(".")
            if os.path.isdir(d) and d != "graficas" and not d.startswith(".")
        )
        if carpetas:
            print("Carpetas disponibles:")
            for i, nombre in enumerate(carpetas, start=1):
                n_csv = len(glob.glob(os.path.join(nombre, "*.csv")))
                print(f"  {i}. {nombre}  ({n_csv} CSV)")
        else:
            print("No hay carpetas en el directorio actual.")

        entrada = input("Selecciona una carpeta (número o ruta) > ").strip().strip('"')

        if entrada.isdigit():
            indice = int(entrada) - 1
            if 0 <= indice < len(carpetas):
                return carpetas[indice]
            print(f"❌ Número fuera de rango, elige entre 1 y {len(carpetas)}\n")
            continue

        if os.path.isdir(entrada):
            return entrada

        print(f"❌ Carpeta no encontrada: {entrada}\n")


if __name__ == "__main__":
    while True:
        carpeta = elegir_carpeta()
        elementos, curvas = procesar_carpeta(carpeta)
        if elementos:
            resumir(elementos)
            guardar_tabla(elementos, carpeta)
            graficar_dispersion(elementos, carpeta)
            graficar_curva_media(elementos, curvas, carpeta)
        else:
            print("❌ No se encontró ningún CSV válido en esa carpeta.")
        if input("\n¿Procesar otra carpeta? (s/n): ").strip().lower().startswith("n"):
            break