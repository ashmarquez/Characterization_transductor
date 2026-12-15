"""
Análisis y graficado del barrido acústico
=========================================
Equivalente acústico de graficar_caracterizacion.py.

Montaje (el que usa barrido_acustico.py; qué canal es cuál se fija ahí con
CANAL_SCOPE_ACUSTICO / CANAL_SCOPE_GEN y queda guardado en el .npz):
    canal ACÚSTICO  = señal del elemento receptor (milivoltios)
    canal GENERADOR = señal del generador de funciones (voltios)

La señal acústica empieza con el ruido ELÉCTRICO (el burst del generador que se
cuela en el receptor) y solo después llega la señal acústica. Ese tramo
eléctrico es idéntico al burst del generador, así que:

    1. Se mide en el canal del generador cuánto dura el burst (del primer al último punto que
       supera UMBRAL_BURST del pico).
    2. Se descarta ese mismo tramo (más GUARDA_CICLOS periodos de margen) del canal acústico.
    3. En lo que queda del canal acústico se busca dónde EMPIEZA la señal acústica (primer punto que
       supera el ruido) y se mide el pico a pico solo en ese tramo: desde su inicio hasta
       la duración del burst + MARGEN_FIN_CICLOS periodos (la señal de un elemento resonante
       "suena" un poco más que el burst). Lo que viene después (reflexiones, ruido) no cuenta.

Entrada : barrido_acustico_<id>_<fecha>_waveforms.npz  (formas de onda completas)
          o el CSV de la tabla ya calculada (solo se grafica)
Salida  : barrido_acustico_<id>_<fecha>.csv            tabla por frecuencia
          graficas/barrido_acustico_<id>_<fecha>.png          Vpp acústico y Vpp generador
          graficas/barrido_acustico_<id>_<fecha>_onda.png     una onda con el tramo eléctrico/acústico marcado
                                                              (sirve para comprobar que la separación es correcta)

Uso:
    python graficar_barrido_acustico.py
"""

import csv
import glob
import json
import os

import numpy as np

# ---- Parámetros de la separación eléctrico / acústico ----
UMBRAL_BURST = 0.15     # fracción del pico del generador para dar el burst por iniciado/terminado
GUARDA_CICLOS = 1.0     # periodos que se descartan del canal acústico tras el final del burst eléctrico
UMBRAL_ACUSTICO = 0.10  # fracción del pico acústico para dar por iniciada la señal acústica (mínimo 5 veces el ruido)
MARGEN_FIN_CICLOS = 3.0 # periodos que se miden tras (inicio acústico + duración del burst)
SNR_MINIMA = 6.0        # pico / ruido por debajo del cual se considera que no hay señal acústica

COLUMNAS = ["frecuencia_kHz", "vpp_acustico_V", "vpp_generador_V", "ganancia",
            "vpp_ch1_total_V", "duracion_electrica_us", "vpp_ruido_V", "detectada", "saturado", "valido"]


# ============================================================
#   SEPARACIÓN ELÉCTRICO / ACÚSTICO
# ============================================================
def separar_electrico_acustico(t, acustico, gen, freq_khz,
                               umbral=UMBRAL_BURST, guarda_ciclos=GUARDA_CICLOS,
                               umbral_ac=UMBRAL_ACUSTICO, margen_fin_ciclos=MARGEN_FIN_CICLOS):
    """Mide el Vpp acústico de UNA frecuencia: quita el tramo eléctrico y acota la señal acústica.

    Devuelve un dict con: vpp_acustico, vpp_generador, vpp_total, duracion_electrica_us, vpp_ruido,
    detectada (hay señal acústica sobre el ruido), valido, motivo y los índices i0, i1 (burst eléctrico),
    i_ac (fin de la zona descartada) e i_on, i_off (tramo acústico donde se mide).
    """
    n = len(acustico)
    dt = float(t[1] - t[0])
    periodo_n = 1.0 / (freq_khz * 1e3 * dt)          # muestras por periodo

    res = {"vpp_acustico": np.nan, "vpp_generador": float(np.ptp(gen)), "vpp_total": float(np.ptp(acustico)),
           "duracion_electrica_us": np.nan, "vpp_ruido": np.nan, "detectada": False, "valido": False,
           "motivo": "", "i0": None, "i1": None, "i_ac": None, "i_on": None, "i_off": None}

    g = gen - np.median(gen)
    pico_gen = float(np.abs(g).max())
    if pico_gen <= 0:
        res["motivo"] = "el generador no tiene señal"
        return res

    idx = np.flatnonzero(np.abs(g) >= umbral * pico_gen)
    i0, i1 = int(idx[0]), int(idx[-1])
    largo_burst = i1 - i0 + 1
    res["i0"], res["i1"] = i0, i1
    res["duracion_electrica_us"] = largo_burst * dt * 1e6

    if i1 >= n - 2:
        res["motivo"] = "el generador sigue activo al final de la ventana (¿onda continua o ventana corta?)"
        return res
    if largo_burst < 2 * periodo_n:
        res["motivo"] = "burst del generador de menos de 2 periodos (¿glitch?)"
        return res

    i_ac = i1 + 1 + int(round(guarda_ciclos * periodo_n))
    res["i_ac"] = i_ac
    tramo = acustico[i_ac:]
    if len(tramo) < periodo_n:
        res["motivo"] = "no queda ventana tras el tramo eléctrico (el burst ocupa casi toda la ventana)"
        return res

    previo = acustico[:max(0, i0 - int(round(periodo_n)))]   # antes del burst: solo ruido
    if len(previo) >= 20:
        res["vpp_ruido"] = float(np.ptp(previo))

    # --- dónde empieza y termina la señal acústica ---
    x = tramo - np.median(tramo)
    pico = float(np.abs(x).max())
    sigma = 1.4826 * float(np.median(np.abs(x)))         # ruido robusto (el tramo es casi todo silencio)
    res["valido"] = True
    if pico < SNR_MINIMA * sigma or pico <= 0:
        # Nada por encima del ruido: se da el suelo de ruido y se marca como no detectada
        res["vpp_acustico"] = float(np.ptp(tramo))
        res["i_on"], res["i_off"] = i_ac, n - 1
        res["motivo"] = "sin señal acústica sobre el ruido"
        return res

    umbral_abs = min(max(umbral_ac * pico, 5 * sigma), 0.5 * pico)
    j0 = int(np.flatnonzero(np.abs(x) >= umbral_abs)[0])
    j1 = min(len(tramo) - 1, j0 + largo_burst + int(round(margen_fin_ciclos * periodo_n)))
    res["vpp_acustico"] = float(np.ptp(tramo[j0:j1 + 1]))
    res["i_on"], res["i_off"] = i_ac + j0, i_ac + j1
    res["detectada"] = True
    return res


def analizar_barrido(freqs, t, acustico, gen, saturado=None,
                     umbral=UMBRAL_BURST, guarda_ciclos=GUARDA_CICLOS):
    """Aplica la separación a todas las frecuencias. Devuelve (tabla: dict de arrays, lista de resultados)."""
    resultados = [separar_electrico_acustico(t, acustico[i], gen[i], freqs[i], umbral, guarda_ciclos)
                  for i in range(len(freqs))]
    vpp_ac = np.array([r["vpp_acustico"] for r in resultados])
    vpp_gen = np.array([r["vpp_generador"] for r in resultados])
    with np.errstate(divide="ignore", invalid="ignore"):
        ganancia = np.where(vpp_gen > 0, vpp_ac / vpp_gen, np.nan)
    tabla = {
        "frecuencia_kHz": np.asarray(freqs, dtype=float),
        "vpp_acustico_V": vpp_ac,
        "vpp_generador_V": vpp_gen,
        "ganancia": ganancia,
        "vpp_ch1_total_V": np.array([r["vpp_total"] for r in resultados]),
        "duracion_electrica_us": np.array([r["duracion_electrica_us"] for r in resultados]),
        "vpp_ruido_V": np.array([r["vpp_ruido"] for r in resultados]),
        "detectada": np.array([int(r["detectada"]) for r in resultados]),
        "saturado": np.zeros(len(freqs), dtype=int) if saturado is None else np.asarray(saturado, dtype=int),
        "valido": np.array([int(r["valido"]) for r in resultados]),
    }
    return tabla, resultados


# ============================================================
#   CSV
# ============================================================
def guardar_tabla_csv(tabla, ruta_csv):
    redondeo = {"frecuencia_kHz": 3, "vpp_acustico_V": 6, "vpp_generador_V": 4, "ganancia": 6,
                "vpp_ch1_total_V": 5, "duracion_electrica_us": 2, "vpp_ruido_V": 6}
    with open(ruta_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLUMNAS)
        for i in range(len(tabla["frecuencia_kHz"])):
            fila = []
            for c in COLUMNAS:
                v = tabla[c][i]
                if c in redondeo:
                    fila.append("" if np.isnan(v) else round(float(v), redondeo[c]))
                else:
                    fila.append(int(v))
            w.writerow(fila)
    print(f"💾 Tabla guardada en: {ruta_csv}")


def leer_tabla_csv(ruta_csv):
    cols = {c: [] for c in COLUMNAS}
    with open(ruta_csv, "r", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            for c in COLUMNAS:
                v = fila[c]
                cols[c].append(float(v) if v != "" else np.nan)
    return {c: np.array(v) for c, v in cols.items()}


# ============================================================
#   GRÁFICAS
# ============================================================
def encontrar_picos(valores, frecuencias, n=2, min_separacion_khz=10):
    """Los n picos más prominentes (mismo criterio que graficar_caracterizacion.py)."""
    from scipy.signal import find_peaks
    v = np.nan_to_num(np.asarray(valores, dtype=float), nan=0.0)
    indices, prop = find_peaks(v, distance=min_separacion_khz, prominence=0)
    if len(indices) == 0:
        return []
    orden = sorted(range(len(indices)), key=lambda k: prop["prominences"][k], reverse=True)
    top = sorted(indices[k] for k in orden[:n])
    return [(frecuencias[i], valores[i]) for i in top]


def graficar(tabla, ruta_csv):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    f = tabla["frecuencia_kHz"]
    vpp_mv = tabla["vpp_acustico_V"] * 1000
    fig, ax = plt.subplots(figsize=(10, 6))

    color_ac = "tab:blue"
    ax.set_xlabel("Frecuencia (kHz)")
    ax.set_ylabel("Vpp acústico (mV)", color=color_ac)
    l1, = ax.plot(f, vpp_mv, color=color_ac, label="Vpp acústico")
    ax.tick_params(axis="y", labelcolor=color_ac)
    ax.grid(True, which="major", linestyle="--", linewidth=0.5, alpha=0.4)

    ax2 = ax.twinx()
    color_gen = "tab:red"
    ax2.set_ylabel("Vpp generador (V)", color=color_gen)
    l2, = ax2.plot(f, tabla["vpp_generador_V"], color=color_gen, label="Vpp generador")
    ax2.tick_params(axis="y", labelcolor=color_gen)
    ax2.set_ylim(0, float(np.nanmax(tabla["vpp_generador_V"])) * 1.2)   # desde 0: si es plano, se ve plano

    for fp, vp in encontrar_picos(vpp_mv, f):
        ax.axvline(fp, color=color_ac, linestyle=":", alpha=0.8)
        ax.annotate(f"{fp:.1f} kHz", xy=(fp, vp), xytext=(5, 5), textcoords="offset points",
                    color=color_ac, fontsize=8)

    ax.legend([l1, l2], [l1.get_label(), l2.get_label()], loc="upper right")
    fig.tight_layout()

    carpeta = os.path.join(os.path.dirname(ruta_csv) or ".", "graficas")
    os.makedirs(carpeta, exist_ok=True)
    ruta_png = os.path.join(carpeta, os.path.basename(ruta_csv).rsplit(".", 1)[0] + ".png")
    fig.savefig(ruta_png, dpi=150)
    plt.close(fig)
    print(f"💾 Gráfica guardada en: {ruta_png}")


def graficar_onda_ejemplo(t, acustico, gen, freqs, tabla, resultados, ruta_csv):
    """Una forma de onda (la de mayor señal acústica) con los tramos marcados, para validar la separación."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    v = np.nan_to_num(tabla["vpp_acustico_V"], nan=-1)
    i = int(np.argmax(v))
    r = resultados[i]
    tu = t * 1e6
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    a1.plot(tu, acustico[i] * 1000, color="tab:blue", linewidth=0.8)
    a1.set_ylabel("Canal acústico (mV)")
    a2.plot(tu, gen[i], color="tab:red", linewidth=0.8)
    a2.set_ylabel("Canal generador (V)")
    a2.set_xlabel("Tiempo (µs)")
    if r["i0"] is not None:
        for a in (a1, a2):
            a.axvspan(tu[r["i0"]], tu[r["i1"]], color="gray", alpha=0.25)
        a1.text(tu[r["i0"]], a1.get_ylim()[1], " tramo eléctrico (descartado)", va="top", fontsize=8)
    if r["i_on"] is not None:
        a1.axvspan(tu[r["i_on"]], tu[r["i_off"]], color="tab:green", alpha=0.15)
        a1.text(tu[r["i_on"]], a1.get_ylim()[0], " tramo acústico medido", va="bottom", fontsize=8)
    for a in (a1, a2):
        a.grid(True, linestyle="--", linewidth=0.5, alpha=0.4)
    titulo = f"{freqs[i]:.0f} kHz"
    titulo += f" - Vpp acústico = {r['vpp_acustico'] * 1000:.2f} mV" if r["valido"] else f" - NO válido: {r['motivo']}"
    a1.set_title(titulo)
    fig.tight_layout()

    carpeta = os.path.join(os.path.dirname(ruta_csv) or ".", "graficas")
    os.makedirs(carpeta, exist_ok=True)
    ruta_png = os.path.join(carpeta, os.path.basename(ruta_csv).rsplit(".", 1)[0] + "_onda.png")
    fig.savefig(ruta_png, dpi=150)
    plt.close(fig)
    print(f"💾 Onda de ejemplo guardada en: {ruta_png}")


# ============================================================
#   PROCESAR UN BARRIDO COMPLETO
# ============================================================
def procesar_barrido(freqs, t, acustico, gen, saturado, ruta_csv,
                     umbral=UMBRAL_BURST, guarda_ciclos=GUARDA_CICLOS):
    """Tabla + CSV + gráficas a partir de las formas de onda. Lo usa también barrido_acustico.py."""
    tabla, resultados = analizar_barrido(freqs, t, acustico, gen, saturado, umbral, guarda_ciclos)
    guardar_tabla_csv(tabla, ruta_csv)

    n_ok = int(tabla["valido"].sum())
    print(f"   {n_ok}/{len(freqs)} frecuencias válidas")
    if n_ok < len(freqs):
        motivos = sorted({r["motivo"] for r in resultados if not r["valido"]})
        for m in motivos:
            print(f"   ⚠️  {m}")
    if n_ok:
        print(f"   {int(tabla['detectada'].sum())}/{len(freqs)} con señal acústica sobre el ruido "
              f"(el resto da el suelo de ruido)")
        dur = tabla["duracion_electrica_us"][tabla["valido"] == 1]
        print(f"   Duración del tramo eléctrico: {np.nanmin(dur):.1f} - {np.nanmax(dur):.1f} µs")

    graficar(tabla, ruta_csv)
    graficar_onda_ejemplo(t, acustico, gen, freqs, tabla, resultados, ruta_csv)
    return tabla


def procesar_npz(ruta_npz, umbral=UMBRAL_BURST, guarda_ciclos=GUARDA_CICLOS):
    d = np.load(ruta_npz)
    meta = json.loads(str(d["meta"])) if "meta" in d.files else {}
    ch_ac = meta.get("canal_acustico", 2)
    ch_gen = meta.get("canal_generador", 1)
    ruta_csv = ruta_npz.replace("_waveforms.npz", ".csv")
    return procesar_barrido(d["freq_kHz"], d["time"], d[f"ch{ch_ac}"], d[f"ch{ch_gen}"],
                            d["saturado"], ruta_csv, umbral, guarda_ciclos)


# ============================================================
#   MAIN
# ============================================================
def elegir_archivo() -> str:
    while True:
        archivos = sorted(
            [a for a in glob.glob("**/barrido_acustico_*_waveforms.npz", recursive=True) if ".venv" not in a] +
            [a for a in glob.glob("**/barrido_acustico_*.csv", recursive=True) if ".venv" not in a])
        if not archivos:
            ruta = input("No hay barridos acústicos aquí. Escribe la ruta del .npz o .csv > ").strip()
            if os.path.isfile(ruta):
                return ruta
            print(f"❌ No encontrado: {ruta}\n")
            continue
        print("Archivos disponibles (.npz = recalcula la tabla, .csv = solo grafica):")
        for i, a in enumerate(archivos, start=1):
            print(f"  {i}. {a}")
        entrada = input("Selecciona un archivo > ").strip()
        if entrada.isdigit() and 0 < int(entrada) <= len(archivos):
            return archivos[int(entrada) - 1]
        if os.path.isfile(entrada):
            return entrada
        print("❌ Opción inválida\n")


if __name__ == "__main__":
    seguir = True
    while seguir:
        ruta = elegir_archivo()
        try:
            if ruta.endswith(".npz"):
                procesar_npz(ruta)
            else:
                graficar(leer_tabla_csv(ruta), ruta)
        except (OSError, KeyError, ValueError) as e:
            print(f"❌ No se pudo procesar {ruta}: {e}")
        if input("¿Deseas procesar otro archivo? (s/n): ").strip().lower().startswith("n"):
            seguir = False
