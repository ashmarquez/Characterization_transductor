"""
Graficado de caracterización de piezoeléctrico 
==============================================================
Lee el CSV generado por el barrido automático (frecuencia_kHz,
vpp_generador_V, vpp_medida_V, desfase_deg) y grafica en una sola
figura con doble eje Y:

    - Eje X: frecuencia (kHz)
    - Eje Y izquierdo: Vpp medido (V)
    - Eje Y derecho: desfase (grados)as

Al final guarda la figura como PNG junto al CSV.
"""

import csv
import matplotlib.pyplot as plt
import os
import glob
from scipy.signal import find_peaks

def leer_csv(ruta_csv: str):
    frecuencias = []
    vpp_gen = []
    vpp_medida = []
    desfase = []
    
    with open(ruta_csv, "r", encoding="utf-8") as f:
        lector = csv.DictReader(f)
        for fila in lector:
            frecuencias.append(float(fila["frecuencia_kHz"]))
            vpp_medida.append(float(fila["vpp_medida_V"]))
            vpp_gen.append(float(fila["vpp_generador_V"]))
            desfase.append(float(fila["desfase_deg"]))

    return frecuencias, vpp_gen, vpp_medida, desfase
    
def encontrar_picos(valores, frecuencias, min_separacion_khz=10):
    indices, propiedades = find_peaks(valores, distance=min_separacion_khz, prominence=0)

    if len(indices) == 0:
        return []

    # Usa prominencia para obervar los picos mas significativos con respecto a su entorno
    orden = sorted(range(len(indices)), key=lambda k: propiedades["prominences"][k], reverse=True)

    # Tomar los 2 picos más prominentes
    top_indices = [indices[k] for k in orden[:2]]

    # Reordenar por frecuencia
    top_indices.sort()

    return [(frecuencias[i], valores[i]) for i in top_indices]

def encontrar_valles(valores, frecuencias, min_separacion_khz=10):
    valores_invertidos = [-v for v in valores]
    indices, propiedades = find_peaks(valores_invertidos, distance=min_separacion_khz, prominence=0)

    if len(indices) == 0:
        return []

    orden = sorted(range(len(indices)), key=lambda k: propiedades["prominences"][k], reverse=True)
    top_indices = [indices[k] for k in orden[:2]]
    top_indices.sort()

    return [(frecuencias[i], valores[i]) for i in top_indices]
    
def calcular_impedancia(vpp_gen, vpp_med, resistencia):
    vpp_gen = float(vpp_gen) / (2 * (2 ** 0.5))  # Convertir de Vpp a Vrms
    vpp_med = float(vpp_med) / (2 * (2 ** 0.5))  # Convertir de Vpp a Vrms
    
    if vpp_med > 0:
        return resistencia * ((vpp_gen - vpp_med) / vpp_med) 
    else:
        return float("nan")

def graficar(frecuencias, desfase, impedancia, ruta_csv: str, titulo: str = ""):
    fig, ax_imp = plt.subplots(figsize=(10, 6))
    if titulo:
        ax_imp.set_title(titulo)

    # --- IMPEDANCIA ---
    impedancias_kohm = [z / 1000 for z in impedancia]
    color_imp = "tab:blue"
    ax_imp.set_xlabel("Frecuencia (kHz)")
    ax_imp.set_ylabel("Impedancia (kΩ)", color=color_imp)
    linea_imp, = ax_imp.plot(frecuencias, impedancias_kohm, color=color_imp, label="Impedancia")
    ax_imp.tick_params(axis="y", labelcolor=color_imp)
    ax_imp.grid(True, which="major", linestyle="--", linewidth=0.5, alpha=0.4)

    # --- DESFASE  ---
    ax_desfase = ax_imp.twinx()
    color_desfase = "tab:red"
    ax_desfase.set_ylabel("Desfase (°)", color=color_desfase)
    linea_desfase, = ax_desfase.plot(frecuencias, desfase, color=color_desfase, label="Desfase")
    ax_desfase.tick_params(axis="y", labelcolor=color_desfase)

    ax_desfase.axhline(0, color="gray", linestyle="-", linewidth=0.8, zorder=1)
    
    # ---  VPP  ---
    #ax_vpp = ax_imp.twinx()
    #ax_vpp.yaxis.set_visible(False)
    #for spine in ax_vpp.spines.values():
    #    spine.set_visible(False)
    #color_vpp = "gray"
    #linea_vpp, = ax_vpp.plot(frecuencias, vpp_medida, color=color_vpp,
    #                          linestyle="--", alpha=0.5, label="Vpp medido (referencia)")
    
    #plt.title("Caracterización piezoeléctrico: Impedancia y desfase vs. Frecuencia")

    # --- Picos ---
    picos_imp = encontrar_picos(impedancias_kohm, frecuencias)
    for freq_pico, val_pico in picos_imp:
        ax_imp.axvline(freq_pico, color=color_imp, linestyle=":", alpha=0.8)
        ax_imp.annotate(f"{freq_pico:.1f} kHz",
                         xy=(freq_pico, val_pico),
                         xytext=(5, 5), textcoords="offset points",
                         color=color_imp, fontsize=8)
        
    lineas = [linea_imp, linea_desfase]
    etiquetas = [l.get_label() for l in lineas]
    ax_imp.legend(lineas, etiquetas, loc="upper right")
   
    # --- Valles ---
    valles_imp = encontrar_valles(impedancias_kohm, frecuencias)
    color_valle = "black"
    for freq_valle, val_valle in valles_imp:
        ax_imp.axvline(freq_valle, color=color_valle, linestyle=":", alpha=0.8)
        ax_imp.annotate(f"{freq_valle:.1f} kHz",
                         xy=(freq_valle, val_valle),
                         xytext=(5, -12), textcoords="offset points",
                         color=color_valle, fontsize=8)

    fig.tight_layout()

    carpeta_graficas = os.path.join(os.path.dirname(ruta_csv) or ".", "graficas")
    os.makedirs(carpeta_graficas, exist_ok=True)
    nombre_base = os.path.basename(ruta_csv).rsplit(".", 1)[0]
    ruta_png = os.path.join(carpeta_graficas, nombre_base + ".png")
    fig.savefig(ruta_png, dpi=150)
    print(f"💾 Gráfica guardada en: {ruta_png}")

    plt.show(block=False)
    plt.pause(0.5)

def elegir_carpeta() -> str:
    while True:
        carpetas = sorted(
        d for d in os.listdir(".")
        if os.path.isdir(d) and d != "graficas"
        )
        csvs_sueltos = sorted(glob.glob("*.csv"))

        opciones =carpetas + csvs_sueltos

        if not opciones:
            print("❌ No se encontraron carpetas ni archivos CSV en el directorio actual.")
            ruta = input("Escribe la ruta completa (carpeta o CSV) > ").strip()
            if os.path.isdir(ruta) or os.path.isfile(ruta):
                return ruta
            print(f"❌ No encontrado: {ruta}\n")
            continue  

        print("Opciones disponibles:")
        for i, nombre in enumerate(opciones, start=1):
            if os.path.isdir(nombre):
                cantidad_csv = len(glob.glob(os.path.join(nombre, "*.csv")))
                print(f"  {i}. {nombre}")
            else:
                print(f"  {i}. {nombre}")

        entrada = input("Selecciona una carpeta > ").strip()

        if entrada.isdigit():
            indice = int(entrada) - 1
            if 0 <= indice < len(opciones):
                return opciones[indice]
            print(f"❌ Número fuera de rango, elige entre 1 y {len(opciones)}\n")
            continue

        if os.path.isdir(entrada) or os.path.isfile(entrada):
            return entrada

        print(f"❌ Carpeta no encontrada: {entrada}\n")

def elegir_csv(carpeta: str) -> str:
    while True:
        archivos_csv = sorted(glob.glob(os.path.join(carpeta,"*.csv")))
        if not archivos_csv:
            print("❌ No se encontraron archivos CSV en el directorio actual.")
            ruta =input("escriba la ruta completa del csv >").strip()
            if os.path.isfile(ruta):
                return ruta
            print("❌ Archivo no encontrado: {ruta}")
            continue

        print("Archivos CSV disponibles:")
        for i, nombre in enumerate(archivos_csv, start=1):
            print(f"  {i}. {nombre}")
        
        entrada = input("Selecciona un archivo > ").strip()
        if entrada.isdigit():
            indice = int(entrada) - 1
            if 0 <= indice < len(archivos_csv):
                return archivos_csv[indice]
            print("❌ Opción inválida. Por favor, selecciona un número válido.")
            continue
        
        if os.path.isfile(entrada):
            return entrada
        
        print("❌ Archivo no encontrado: {entrada}. Por favor, selecciona un archivo válido.")

if __name__ == "__main__":
    seguir = True
    
    RESISTENCIA = 1000.0  # ohmios, resistencia en serie con el piezoeléctrico

    while seguir:
        seleccion = elegir_carpeta()

        if os.path.isfile(seleccion):
            ruta_csv = seleccion
        else: 
            ruta_csv = elegir_csv(seleccion)

        try:
            frecuencias, vpp_gen, vpp_medida, desfase = leer_csv(ruta_csv)
            impedancia = [calcular_impedancia(vpp_gen, vpp_med, RESISTENCIA) for vpp_gen, vpp_med in zip(vpp_gen, vpp_medida)]
        except FileNotFoundError:
            print(f"❌ No se encontró el archivo: {ruta_csv}")
        except KeyError as e:
            print(f"❌ El CSV no tiene la columna esperada: {e}")
        else:
            titulo = input("Título de la gráfica (Enter para dejarla sin título) > ").strip()
            graficar(frecuencias, desfase, impedancia, ruta_csv, titulo)

        respuesta = input("¿Deseas graficar otro archivo? (s/n): ").strip().lower()
        if respuesta.startswith("n"):
            seguir = False
