"""
Verificación del pico de un barrido acústico (¿es señal real o ruido?)
=====================================================================
Lee un barrido_acustico_*_waveforms.npz y NO modifica el CSV ni las gráficas existentes: solo crea
    <base>_verificacion.csv
    graficas/<base>_verificacion.png

Qué hace: en la misma ventana acústica que usa graficar_barrido_acustico.py, en vez del Vpp
(máximo - mínimo, que cuenta todo el ruido de banda ancha) calcula la amplitud SOLO a la frecuencia
de excitación (DFT de un bin, como un lock-in). El ruido fuera de esa frecuencia no suma.
Además mide el mismo valor en un tramo sin señal (antes del burst) = piso de ruido a esa frecuencia.

Cómo leerlo:
  - Si la curva filtrada conserva el pico y está muy por encima del piso -> el pico es real.
  - Si el Vpp normal tiene pico y el filtrado no -> era ruido.
  - Aviso si el máximo cae en el borde del rango barrido (el pico real puede estar fuera).

Uso:  python verificar_barrido_acustico.py [archivo_waveforms.npz]
"""
import glob
import json
import os
import sys

import numpy as np

from graficar_barrido_acustico import separar_electrico_acustico, UMBRAL_BURST, GUARDA_CICLOS


def amplitud_en_f(x, dt, f_hz):
    """Vpp equivalente de la componente senoidal a f_hz en x (DFT de un solo bin)."""
    x = np.asarray(x, float)
    x = x - x.mean()
    t = np.arange(len(x)) * dt
    c = np.sum(x * np.exp(-2j * np.pi * f_hz * t)) / len(x)
    return 4.0 * abs(c)          # amplitud = 2|c|, pico a pico = 2*amplitud


def verificar(ruta_npz):
    d = np.load(ruta_npz)
    meta = json.loads(str(d["meta"])) if "meta" in d.files else {}
    ch_ac, ch_gen = meta.get("canal_acustico", 2), meta.get("canal_generador", 1)
    freqs, t = d["freq_kHz"], d["time"]
    ac, gen = d[f"ch{ch_ac}"], d[f"ch{ch_gen}"]
    dt = float(t[1] - t[0])

    filas = []
    for k, f in enumerate(freqs):
        r = separar_electrico_acustico(t, ac[k], gen[k], f, UMBRAL_BURST, GUARDA_CICLOS)
        a_vpp, a_fil, ruido = r["vpp_acustico"], np.nan, np.nan
        if r["valido"] and r["i_on"] is not None:
            i_on, i_off = r["i_on"], r["i_off"]
            n = i_off - i_on + 1
            a_fil = amplitud_en_f(ac[k][i_on:i_off + 1], dt, f * 1e3)
            # piso de ruido: mismo largo, mismo método, en un tramo sin señal
            previo = ac[k][:max(0, r["i0"] - 2)]
            if len(previo) >= n:
                ruido = amplitud_en_f(previo[-n:], dt, f * 1e3)
            else:
                cola = ac[k][i_off + 1:]
                if len(cola) >= n:
                    ruido = amplitud_en_f(cola[-n:], dt, f * 1e3)
        filas.append((f, a_vpp, a_fil, ruido))
    tab = np.array(filas, float)
    return tab


def main(ruta_npz):
    tab = verificar(ruta_npz)
    f, vpp, fil, rui = tab.T
    base = os.path.basename(ruta_npz).replace("_waveforms.npz", "")
    carpeta = os.path.dirname(ruta_npz)
    ruta_csv = os.path.join(carpeta, f"{base}_verificacion.csv")
    np.savetxt(ruta_csv, tab, delimiter=",", fmt="%.6g",
               header="frecuencia_kHz,vpp_acustico_V,amplitud_filtrada_Vpp_V,ruido_a_f_Vpp_V", comments="")

    import matplotlib
    if not os.environ.get("DISPLAY") and not os.environ.get("MPLBACKEND"):
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    esc, un = (1e3, "mV") if np.nanmax(vpp) < 1 else (1, "V")
    fig, ax = plt.subplots(figsize=(11, 5.5))
    ax.plot(f, vpp * esc, "o-", ms=3, color="0.6", label="Vpp acústico (actual, con todo el ruido)")
    ax.plot(f, fil * esc, "o-", ms=4, color="tab:blue", label="Amplitud filtrada a la frecuencia de excitación")
    ax.plot(f, rui * esc, "--", color="tab:red", label="Piso de ruido a esa frecuencia (mismo método)")
    i = int(np.nanargmax(fil))
    ax.axvline(f[i], color="tab:green", ls=":", label=f"Máx. filtrado: {fil[i]*esc:.2f} {un} a {f[i]:.0f} kHz")
    ax.set_xlabel("Frecuencia (kHz)")
    ax.set_ylabel(f"Vpp ({un})"); ax.set_ylim(bottom=0)
    ax.set_title(f"Verificación del pico - {base}")
    ax.grid(alpha=0.3)
    ax.legend(loc="lower center", ncol=2, fontsize=8)
    os.makedirs(os.path.join(carpeta or ".", "graficas"), exist_ok=True)
    ruta_png = os.path.join(carpeta or ".", "graficas", f"{base}_verificacion.png")
    fig.tight_layout()
    fig.savefig(ruta_png, dpi=150)

    snr = fil[i] / rui[i] if rui[i] and not np.isnan(rui[i]) else np.nan
    print(f"Máximo filtrado: {fil[i]*1e3:.2f} mV a {f[i]:.0f} kHz  (piso a esa f: {rui[i]*1e3:.3f} mV, relación {snr:.0f}x)")
    print(f"Máximo del Vpp actual: {np.nanmax(vpp)*1e3:.2f} mV a {f[int(np.nanargmax(vpp))]:.0f} kHz")
    if i in (0, len(f) - 1):
        print(f"⚠️  El máximo está en el borde del rango ({f[0]:.0f}-{f[-1]:.0f} kHz): el pico real puede estar fuera. Amplía el barrido.")
    print(f"💾 {ruta_csv}\n💾 {ruta_png}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        arch = sorted(a for a in glob.glob("**/barrido_acustico_*_waveforms.npz", recursive=True) if ".venv" not in a)
        for n, a in enumerate(arch, 1):
            print(f"  {n}. {a}")
        main(arch[int(input("Selecciona un archivo > ")) - 1])
