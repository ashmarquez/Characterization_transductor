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
TOLERANCIA_MESETA = 0.02  # la meseta del máximo son las frecuencias con Vpp >= (1 - esto) * máximo
HUECO_MESETA = 3        # puntos seguidos por debajo del umbral que se toleran dentro de la meseta (ruido de 0,1 V)

COLUMNAS = ["frecuencia_kHz", "vpp_acustico_V", "vpp_generador_V", "ganancia",
            "vpp_ch1_total_V", "duracion_electrica_us", "vpp_ruido_V", "detectada", "solape", "saturado", "valido"]


# ============================================================
#   SEPARACIÓN ELÉCTRICO / ACÚSTICO
# ============================================================
def separar_electrico_acustico(t, acustico, gen, freq_khz,
                               umbral=UMBRAL_BURST, guarda_ciclos=GUARDA_CICLOS,
                               umbral_ac=UMBRAL_ACUSTICO, margen_fin_ciclos=MARGEN_FIN_CICLOS):
    """Mide el Vpp acústico de UNA frecuencia: quita el tramo eléctrico y acota la señal acústica.

    Devuelve un dict con: vpp_acustico, vpp_generador, vpp_total, duracion_electrica_us, vpp_ruido,
    detectada (hay señal acústica sobre el ruido), solape (el burst eléctrico se pisa con la llegada acústica), valido, motivo y los índices i0, i1 (burst eléctrico),
    i_ac (fin de la zona descartada) e i_on, i_off (tramo acústico donde se mide).
    """
    n = len(acustico)
    dt = float(t[1] - t[0])
    periodo_n = 1.0 / (freq_khz * 1e3 * dt)          # muestras por periodo

    res = {"vpp_acustico": np.nan, "vpp_generador": float(np.ptp(gen)), "vpp_total": float(np.ptp(acustico)),
           "duracion_electrica_us": np.nan, "vpp_ruido": np.nan, "detectada": False, "solape": False, "valido": False,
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
    # Si la señal acústica ya estaba en marcha al terminar la zona descartada, el burst eléctrico se
    # solapa con la llegada acústica: se ha perdido el principio y el Vpp no es fiable.
    res["solape"] = j0 == 0
    return res


def racha_maxima(mascara):
    """Longitud de la racha más larga de True seguidos."""
    if not mascara.any():
        return 0
    cambios = np.flatnonzero(np.diff(np.concatenate(([0], mascara.astype(int), [0]))))
    return int((cambios[1::2] - cambios[0::2]).max())


def saturado_en_tramo(acustico, resultados, freqs, dt, min_repeticiones=20):
    """1 en las frecuencias cuyo TRAMO ACÚSTICO está realmente recortado por el ADC del osciloscopio.

    Un recorte real deja la cima (o el fondo) PLANA: varias muestras seguidas en el mismo valor. Un pico
    normal, aunque su valor máximo se repita entre frecuencias por la cuantización del osciloscopio, toca ese
    valor en 1-2 muestras y tiene muestras distintas a ambos lados. Por eso se exige una racha plana de al menos
    max(4, 10 % del periodo) muestras en el nivel de recorte (techo/suelo = extremo global muy repetido).
    Los picos eléctricos suelen recortarse y no importan: se descartan.
    """
    hi, lo = float(acustico.max()), float(acustico.min())
    techo = hi if (acustico >= hi - 1e-4).sum() >= min_repeticiones else None
    suelo = lo if (acustico <= lo + 1e-4).sum() >= min_repeticiones else None
    sat = np.zeros(len(resultados), dtype=int)
    for i, r in enumerate(resultados):
        if r["i_on"] is None:
            continue
        tramo = acustico[i][r["i_on"]:r["i_off"] + 1]
        minimo_plano = max(4, int(round(0.10 / (freqs[i] * 1e3 * dt))))
        for nivel, mascara in ((techo, None if techo is None else tramo >= techo - 1e-4),
                               (suelo, None if suelo is None else tramo <= suelo + 1e-4)):
            if mascara is not None and racha_maxima(mascara) >= minimo_plano:
                sat[i] = 1
    return sat


def marcar_solape(t, freqs, resultados):
    """Marca las frecuencias donde la zona descartada (burst eléctrico + guarda) alcanza la llegada acústica.

    El tiempo de llegada es el mismo a todas las frecuencias (es la distancia / velocidad del sonido), así que
    se estima a partir de las frecuencias donde la separación es clara (la señal acústica empieza más de un
    periodo después de la zona descartada) y se compara con el final de la zona descartada de cada frecuencia.
    """
    dt = float(t[1] - t[0])
    claros = [t[r["i_on"]] for r, f in zip(resultados, freqs)
              if r["detectada"] and (r["i_on"] - r["i_ac"]) * dt * f * 1e3 >= 1.0]
    if len(claros) < 5:
        return None
    t_llegada = float(np.median(claros))
    for r, f in zip(resultados, freqs):
        if r["i_ac"] is not None and r["detectada"]:
            r["solape"] = bool(r["solape"] or t[min(r["i_ac"], len(t) - 1)] >= t_llegada - 0.5 / (f * 1e3))
    return t_llegada


def analizar_barrido(freqs, t, acustico, gen,
                     umbral=UMBRAL_BURST, guarda_ciclos=GUARDA_CICLOS):
    """Aplica la separación a todas las frecuencias. Devuelve (tabla: dict de arrays, lista de resultados)."""
    resultados = [separar_electrico_acustico(t, acustico[i], gen[i], freqs[i], umbral, guarda_ciclos)
                  for i in range(len(freqs))]
    marcar_solape(t, freqs, resultados)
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
        "solape": np.array([int(r["solape"]) for r in resultados]),
        "saturado": saturado_en_tramo(acustico, resultados, freqs, float(t[1] - t[0])),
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
                v = fila.get(c, "")
                cols[c].append(float(v) if v != "" else (0.0 if c in ("solape", "saturado") else np.nan))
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


def zona_solape(f, solape, hueco_khz=15):
    """Frecuencia donde termina la zona de solape de las frecuencias BAJAS (None si no hay).

    El solape es un bloque que empieza en la frecuencia inicial (con algún hueco por el ruido). Un punto
    marcado suelto, lejos de ese bloque, es un glitch y no debe extender la zona.
    """
    marcadas = f[solape == 1]
    if len(marcadas) == 0 or marcadas[0] > f.min() + hueco_khz:
        return None
    fin = marcadas[0]
    for x in marcadas[1:]:
        if x - fin > hueco_khz:
            break
        fin = x
    return float(fin)


def meseta_del_maximo(vpp, fiable, i_max):
    """Índices (inicio, fin) de la zona continua alrededor del máximo con Vpp >= (1 - TOLERANCIA_MESETA) * máximo.

    Se toleran huecos de hasta HUECO_MESETA puntos (el ruido de 0,1 V hace que un punto suelto baje del umbral)
    y no se entra en las frecuencias no fiables.
    """
    umbral = vpp[i_max] * (1 - TOLERANCIA_MESETA)
    ok = fiable & (vpp >= umbral)

    def extender(paso):
        k, ultimo = i_max, i_max
        while 0 <= k + paso < len(vpp) and fiable[k + paso] and (k + paso - ultimo) * paso <= HUECO_MESETA:
            k += paso
            if ok[k]:
                ultimo = k
        return ultimo
    return extender(-1), extender(+1)


def graficar(tabla, ruta_csv, titulo=""):
    """Vpp acústico frente a la frecuencia, con el máximo marcado (frecuencia y valor)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    f = tabla["frecuencia_kHz"]
    en_voltios = np.nanmax(tabla["vpp_acustico_V"]) >= 1.0       # mV si la señal es pequeña, V si es grande
    escala, unidad = (1.0, "V") if en_voltios else (1000.0, "mV")
    vpp = tabla["vpp_acustico_V"] * escala
    fin_solape = zona_solape(f, tabla["solape"])
    fiable = tabla["solape"] == 0
    if fin_solape is not None:
        fiable &= f > fin_solape

    fig, ax = plt.subplots(figsize=(10, 6))
    # Puntos sueltos mal medidos (solape marcado fuera de la zona baja): se interpolan entre sus vecinos buenos
    # SOLO en la gráfica; el CSV conserva el valor medido.
    suelto = (tabla["solape"] == 1) & ~np.isnan(vpp)
    if fin_solape is not None:
        suelto &= f > fin_solape
    vpp_dibujo = vpp.copy()
    if suelto.any() and (~suelto & ~np.isnan(vpp)).sum() >= 2:
        buenos = ~suelto & ~np.isnan(vpp)
        vpp_dibujo[suelto] = np.interp(f[suelto], f[buenos], vpp[buenos])
    ax.plot(f, vpp_dibujo, color="tab:blue")
    if suelto.any():
        ax.plot(f[suelto], vpp_dibujo[suelto], "o", mfc="none", mec="tab:gray", markersize=5,
                label=f"interpolado ({suelto.sum()} punto(s) mal medido(s))")
    ax.set_xlabel("Frecuencia (kHz)")
    ax.set_ylabel(f"Vpp acústico ({unidad})")
    ax.grid(True, which="major", linestyle="--", linewidth=0.5, alpha=0.4)

    # Frecuencias donde el burst eléctrico se pisa con la llegada acústica: el valor no es fiable
    if fin_solape is not None:
        ax.axvspan(f.min(), fin_solape, color="gray", alpha=0.15)
        ax.text(f.min(), ax.get_ylim()[1], " burst eléctrico solapado\n con la señal acústica: no fiable",
                va="top", fontsize=8, color="dimgray")
    if tabla["saturado"].any():
        sat = tabla["saturado"] == 1
        ax.plot(f[sat], vpp[sat], "r.", markersize=4, label="tramo acústico recortado")

    # Máximo y su meseta (solo entre las frecuencias fiables)
    candidatos = np.where(fiable & ~np.isnan(vpp), vpp, -np.inf)
    if np.isfinite(candidatos.max()):
        i = int(np.argmax(candidatos))
        i0, i1 = meseta_del_maximo(vpp, fiable, i)
        f_lo, f_hi = f[i0], f[i1]
        v_lo = float(np.nanmin(vpp[i0:i1 + 1]))
        ax.axvspan(f_lo, f_hi, color="tab:orange", alpha=0.25,
                   label=f"Meseta del máximo (≥ {100 * (1 - TOLERANCIA_MESETA):.0f} %): "
                         f"{f_lo:.0f}-{f_hi:.0f} kHz, {v_lo:.2f}-{vpp[i]:.2f} {unidad}\n"
                         f"centro ≈ {(f_lo + f_hi) / 2:.0f} kHz")
        ax.plot(f[i], vpp[i], "o", color="tab:red", zorder=5,
                label=f"Máximo: {vpp[i]:.2f} {unidad} a {f[i]:.0f} kHz")
        print(f"   Máximo: {vpp[i]:.2f} {unidad} a {f[i]:.0f} kHz; meseta {f_lo:.0f}-{f_hi:.0f} kHz "
              f"({v_lo:.2f}-{vpp[i]:.2f} {unidad})")
    if titulo:
        ax.set_title(titulo)
    ax.legend(loc="lower right", fontsize=9)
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
def procesar_barrido(freqs, t, acustico, gen, ruta_csv,
                     umbral=UMBRAL_BURST, guarda_ciclos=GUARDA_CICLOS, titulo=""):
    """Tabla + CSV + gráficas a partir de las formas de onda. Lo usa también barrido_acustico.py."""
    tabla, resultados = analizar_barrido(freqs, t, acustico, gen, umbral, guarda_ciclos)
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
        n_sat = int(tabla["saturado"].sum())
        fin_sol = zona_solape(tabla["frecuencia_kHz"], tabla["solape"])
        if fin_sol is not None:
            print(f"   ⚠️  Por debajo de {fin_sol:.0f} kHz el burst eléctrico se solapa con la llegada acústica: no es fiable "
                  f"(para bajar, usa menos ciclos en el burst o más distancia)")
        n_suelto = int(tabla["solape"].sum()) - (int(((tabla["solape"] == 1) & (tabla["frecuencia_kHz"] <= (fin_sol or 0))).sum()))
        if n_suelto:
            f_su = tabla["frecuencia_kHz"][(tabla["solape"] == 1) & (tabla["frecuencia_kHz"] > (fin_sol or 0))]
            print(f"   ⚠️  {n_suelto} punto(s) sueltos mal medidos (glitch): {', '.join(f'{x:.0f}' for x in f_su[:6])} kHz")
        if n_sat:
            print(f"   ⚠️  {n_sat} frecuencias con el tramo ACÚSTICO recortado por el osciloscopio: sube V/div")
        dur = tabla["duracion_electrica_us"][tabla["valido"] == 1]
        print(f"   Duración del tramo eléctrico: {np.nanmin(dur):.1f} - {np.nanmax(dur):.1f} µs")

    graficar(tabla, ruta_csv, titulo)
    graficar_onda_ejemplo(t, acustico, gen, freqs, tabla, resultados, ruta_csv)
    return tabla


def procesar_npz(ruta_npz, umbral=UMBRAL_BURST, guarda_ciclos=GUARDA_CICLOS, titulo=""):
    d = np.load(ruta_npz)
    meta = json.loads(str(d["meta"])) if "meta" in d.files else {}
    ch_ac = meta.get("canal_acustico", 2)
    ch_gen = meta.get("canal_generador", 1)
    ruta_csv = ruta_npz.replace("_waveforms.npz", ".csv")
    return procesar_barrido(d["freq_kHz"], d["time"], d[f"ch{ch_ac}"], d[f"ch{ch_gen}"],
                            ruta_csv, umbral, guarda_ciclos, titulo)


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
        titulo = input("Título de la gráfica (Enter para dejarla sin título) > ").strip()
        try:
            if ruta.endswith(".npz"):
                procesar_npz(ruta, titulo=titulo)
            else:
                graficar(leer_tabla_csv(ruta), ruta, titulo)
        except (OSError, KeyError, ValueError) as e:
            print(f"❌ No se pudo procesar {ruta}: {e}")
        if input("¿Deseas procesar otro archivo? (s/n): ").strip().lower().startswith("n"):
            seguir = False
