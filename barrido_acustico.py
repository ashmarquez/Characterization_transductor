"""
Barrido acústico de un elemento piezoeléctrico individual
=========================================================
Igual que caracterizacion_piezo.py (mismo flujo, mismo generador, mismos
parámetros de barrido), pero en lugar de medir la impedancia eléctrica mide la
señal ACÚSTICA recibida por un hidrófono y guarda la FORMA DE ONDA COMPLETA
en cada frecuencia, como hace scanner_tank_control (CURVe? binario, ventana
centrada en la pantalla, escalado en voltios, .npz).

Conexión:
    - Generador AFG1022  -> elemento bajo prueba (emite)
    - Osciloscopio CH1   -> salida del generador (referencia / trigger)
    - Osciloscopio CH2   -> hidrófono (señal acústica)

Flujo:
    1. Se pide el identificador del elemento
    2. Prechequeo de ambos equipos
    3. Se recorre la frecuencia (por defecto 100-600 kHz, paso 1 kHz); en cada
       paso se espera, se hace UNA adquisición y se transfieren los canales
    4. Se guardan:
         barrido_acustico_<id>_<fecha>_waveforms.npz   formas de onda completas
         barrido_acustico_<id>_<fecha>.csv             frecuencia, Vpp CH1, Vpp CH2
         barrido_acustico_<id>_<fecha>.png             Vpp del hidrófono vs frecuencia
    5. Se pregunta si repetir, evaluar otro elemento o salir

Contenido del .npz (mismo criterio que el scanner tank):
    freq_kHz   (N,)      frecuencia de cada punto
    time       (M,)      eje de tiempos en s (igual para todos los puntos)
    ch1, ch2   (N, M)    tensión en V, float32 (solo los canales guardados)
    saturado   (N,)      True si algún canal tocó el fondo de escala del ADC
    meta       JSON      ajustes del osciloscopio y del barrido

IMPORTANTE: durante el barrido NO se debe tocar la escala vertical, la base de
tiempos ni el trigger del osciloscopio: el escalado se lee una sola vez al
empezar. Si se cambia, las tensiones guardadas serían erróneas.

Uso:
    python barrido_acustico.py           # con equipos
    python barrido_acustico.py --sim     # simulador, sin equipos
"""

import csv
import glob
import json
import os
import re
import sys
import time
from datetime import datetime

import numpy as np

from caracterizacion_piezo import TektronixScope, AFG1022, solicitar_identificador_piezo


# ============================================================
#   OSCILOSCOPIO con transferencia de forma de onda
# ============================================================
class ScopeWaveform(TektronixScope):
    """TektronixScope + adquisición de la forma de onda completa."""

    PUNTOS = 5000          # puntos transferidos por canal (como SCAN_POINTS del scanner tank)
    SATURACION_ADC = 126   # |valor crudo| >= esto => señal recortada (rango int8: ±127)

    def __init__(self, port: str, retardo_consulta: float = 0.2):
        super().__init__(port)
        self.retardo = retardo_consulta
        self.escalado = {}      # canal -> dict con ymult, yoff, yzero
        self.ventana = None     # dict con start, n, xincr, xzero

    # ---------- E/S de bajo nivel ----------
    def _consulta(self, cmd: str, nbytes: int = 4096) -> str:
        self._write(cmd)
        time.sleep(self.retardo)
        return self._read(nbytes)

    def _consulta_linea(self, cmd: str, nbytes: int = 4096, max_lecturas: int = 20) -> str:
        """Respuesta que puede llegar en varios paquetes USBTMC: lee hasta el salto de línea."""
        self._write(cmd)
        time.sleep(self.retardo)
        raw = self.scope.read(nbytes)
        for _ in range(max_lecturas):
            if raw.endswith(b'\n'):
                break
            raw += self.scope.read(nbytes)
        return raw.decode('utf-8', errors='ignore').strip()

    def _consulta_float(self, cmd: str) -> float:
        return float(self._consulta(cmd))

    def _leer_bloque(self, max_lecturas: int = 50) -> bytes:
        """Lee un bloque IEEE 488.2 de longitud definida (#<n><len><datos>), en varias lecturas si hace falta."""
        raw = self.scope.read(65536)
        for _ in range(max_lecturas):
            ini = raw.find(b'#')
            if ini >= 0 and len(raw) >= ini + 2:
                n = int(raw[ini + 1:ini + 2])
                if len(raw) >= ini + 2 + n:
                    total = ini + 2 + n + int(raw[ini + 2:ini + 2 + n])
                    if len(raw) >= total:
                        break
            raw += self.scope.read(65536)
        return parse_bloque(raw)

    # ---------- preparación (una vez por barrido) ----------
    def _preambulo(self) -> dict:
        """Escalado horizontal y vertical del canal DATa:SOUrce actual (1 consulta; si falla, una por valor)."""
        try:
            partes = re.split(r';(?=(?:[^"]*"[^"]*")*[^"]*$)', self._consulta_linea('WFMPre?'))
            m = re.search(r'(\d+) points', partes[5])
            if len(partes) >= 22 and m:
                f = [float(x) for x in partes[9:12] + partes[13:22]]
                return {'xincr': f[0], 'xzero': f[1], 'ymult': f[3], 'yoff': f[4], 'yzero': f[5],
                        'hscale': f[7], 'hdelay': f[10], 'hpos': f[11], 'n_registro': int(m.group(1))}
        except (ValueError, IndexError):
            pass
        return {'xincr': self._consulta_float('WFMPre:XINcr?'),
                'xzero': self._consulta_float('WFMPre:XZEro?'),
                'ymult': self._consulta_float('WFMPre:YMUlt?'),
                'yoff': self._consulta_float('WFMPre:YOFf?'),
                'yzero': self._consulta_float('WFMPre:YZEro?'),
                'hscale': self._consulta_float('HORizontal:SCAle?'),
                'hdelay': self._consulta_float('HORizontal:DELay:TIMe?'),
                'hpos': self._consulta_float('HORizontal:POSition?'),
                'n_registro': int(float(self._consulta('HORizontal:RECOrdlength?')))}

    def _seleccionar_fuente(self, canal: int):
        # El escalado depende de la fuente y del ancho de dato: fijarlos ANTES de preguntarlo.
        self._write(f'DATa:SOUrce CH{canal}')
        self._write('DATa:ENCdg RIBinary')
        self._write('DATa:WIDth 1')

    def preparar_captura(self, canales):
        """Fija la ventana de transferencia (centrada en la pantalla) y lee el escalado de cada canal."""
        self.escalado = {}
        self.ventana = None
        for canal in canales:
            self._seleccionar_fuente(canal)
            pre = self._preambulo()
            if self.ventana is None:
                # La pantalla muestra solo parte del registro: centrar la ventana en el centro de la pantalla
                t_centro = pre['hdelay'] + (0.5 - pre['hpos'] / 100.0) * 10.0 * pre['hscale']
                centro = int(round((t_centro - pre['xzero']) / pre['xincr'])) + 1
                n = min(self.PUNTOS, pre['n_registro'])
                ini = min(max(centro - n // 2, 1), pre['n_registro'] - n + 1)
                self._write(f'DATa:STARt {ini}')
                self._write(f'DATa:STOP {ini + n - 1}')
                self.ventana = {'start': ini, 'n': n, 'xincr': pre['xincr'], 'xzero': pre['xzero'],
                                'hscale': pre['hscale'], 'hdelay': pre['hdelay'], 'n_registro': pre['n_registro']}
            self.escalado[canal] = {k: pre[k] for k in ('ymult', 'yoff', 'yzero')}
        v = self.ventana
        t0 = v['xzero'] + (v['start'] - 1) * v['xincr']
        return np.arange(v['n']) * v['xincr'] + t0

    # ---------- adquisición (una por frecuencia) ----------
    def capturar(self, canales, promedios: int = 1, timeout: float = None):
        """UNA adquisición y luego la transferencia de cada canal desde ese mismo registro.

        Espera a que termine la secuencia (ACQuire:STATE?) en lugar de dormir un tiempo fijo; si el
        osciloscopio no dispara lanza TimeoutError. Devuelve ({canal: voltios}, saturado).
        """
        if timeout is None:
            timeout = 10.0 + 0.5 * max(1, promedios)
        if promedios > 1:
            self._write('ACQuire:MODe AVErage')
            self._write(f'ACQuire:NUMAVg {promedios}')
        else:
            self._write('ACQuire:MODe SAMple')
        self._write('ACQuire:STOPAfter SEQuence')
        self._write('ACQuire:STATE RUN')
        try:
            limite = time.monotonic() + timeout
            while True:
                time.sleep(0.05)
                if self._consulta('ACQuire:STATE?').strip() in ('0', 'STOP'):
                    break
                if time.monotonic() > limite:
                    raise TimeoutError(
                        f"El osciloscopio no terminó la adquisición en {timeout:.0f} s "
                        f"(¿sin trigger? revisa fuente, nivel y modo del trigger)")
            volt, saturado = {}, False
            for canal in canales:
                self._write(f'DATa:SOUrce CH{canal}')
                self._write('DATa:ENCdg RIBinary')
                self._write('DATa:WIDth 1')
                self._write('CURVe?')
                time.sleep(self.retardo)
                crudo = np.frombuffer(self._leer_bloque(), dtype=np.int8).astype(np.float64)
                if len(crudo) != self.ventana['n']:
                    raise RuntimeError(f"Transferencia CURVe? truncada en CH{canal}: "
                                       f"{len(crudo)} puntos de {self.ventana['n']}")
                esc = self.escalado[canal]
                volt[canal] = ((crudo - esc['yoff']) * esc['ymult'] + esc['yzero']).astype(np.float32)
                saturado = saturado or bool(np.abs(crudo).max() >= self.SATURACION_ADC)
        finally:
            # Dejar el osciloscopio en marcha libre para que el panel siga funcionando
            self._write('ACQuire:STOPAfter RUNSTop')
            self._write('ACQuire:STATE RUN')
        return volt, saturado

    def ajustes(self) -> dict:
        """Ajustes del panel que quedan registrados en el .npz."""
        info = {}
        for clave, cmd in (('trigger_fuente', 'TRIGger:A:EDGE:SOUrce?'),
                           ('trigger_nivel_V', 'TRIGger:A:LEVel?'),
                           ('idn', '*IDN?')):
            try:
                info[clave] = self._consulta(cmd)
            except Exception:
                info[clave] = None
        for canal in self.escalado:
            try:
                info[f'ch{canal}_V_div'] = self._consulta(f'CH{canal}:SCAle?')
            except Exception:
                info[f'ch{canal}_V_div'] = None
        return info


def parse_bloque(raw: bytes) -> bytes:
    """Carga útil de un bloque IEEE 488.2 de longitud definida: ``#<n><len><datos>``."""
    ini = raw.find(b'#')
    if ini < 0 or ini + 2 > len(raw):
        raise ValueError("La respuesta no tiene cabecera de bloque (#...)")
    n = int(raw[ini + 1:ini + 2])
    if n == 0:
        raise ValueError("Bloque de longitud indefinida (#0) no soportado")
    largo = int(raw[ini + 2:ini + 2 + n])
    datos = raw[ini + 2 + n:ini + 2 + n + largo]
    if len(datos) != largo:
        raise ValueError(f"Bloque truncado: la cabecera dice {largo} bytes, llegaron {len(datos)}")
    return datos


def buscar_usbtmc(texto_idn: str):
    """Ruta /dev/usbtmcX cuyo *IDN? contiene `texto_idn` (el orden usbtmc0/1 cambia entre sesiones)."""
    for ruta in sorted(glob.glob('/dev/usbtmc*')):
        try:
            with open(ruta, 'r+b', buffering=0) as f:
                f.write(b'*IDN?')
                time.sleep(0.3)
                if texto_idn.upper() in f.read(1024).decode('utf-8', errors='ignore').upper():
                    return ruta
        except OSError:
            continue
    return None


# ============================================================
#   SIMULADOR (para probar el flujo sin equipos)
# ============================================================
class GeneradorSim:
    canal = 1

    def __init__(self):
        self.freq_khz = 100.0
        self.is_connected = True

    def connect(self):
        print("✅ Generador SIMULADO")
        return True

    def output_enabled(self): return True
    def get_amplitude(self): return 10.4
    def get_frequency_hz(self): return self.freq_khz * 1000
    def set_frequency_khz(self, f): self.freq_khz = f
    def disconnect(self): pass


class ScopeSim(ScopeWaveform):
    """Osciloscopio simulado: CH1 = generador, CH2 = hidrófono con una resonancia en 270 kHz."""

    def __init__(self, gen: GeneradorSim):
        super().__init__("sim")
        self.gen = gen
        self.rng = np.random.default_rng(0)

    def connect(self):
        self.is_connected = True
        print("✅ Osciloscopio SIMULADO")
        return True

    def is_channel_active(self, canal): return True

    def _amp_hidrofono(self):
        f = self.gen.freq_khz
        return 0.05 + 0.6 / (1 + ((f - 270) / 25) ** 2)   # Vpp

    def measure_peak_to_peak(self, canal):
        return 10.4 if canal == 1 else self._amp_hidrofono()

    def preparar_captura(self, canales):
        self.escalado = {c: {} for c in canales}
        self.ventana = {'start': 1, 'n': self.PUNTOS, 'xincr': 8e-9, 'xzero': -20e-6,
                        'hscale': 4e-6, 'hdelay': 0.0, 'n_registro': 20000}
        return np.arange(self.PUNTOS) * 8e-9 - 20e-6

    def capturar(self, canales, promedios=1, timeout=None):
        t = np.arange(self.PUNTOS) * 8e-9 - 20e-6
        w = 2 * np.pi * self.gen.freq_khz * 1e3
        volt = {1: (5.2 * np.sin(w * t)).astype(np.float32),
                2: (self._amp_hidrofono() / 2 * np.sin(w * (t - 30e-6))
                    + 0.004 * self.rng.standard_normal(t.size)).astype(np.float32)}
        return {c: volt[c] for c in canales}, False

    def ajustes(self): return {'idn': 'SIMULADO'}


# ============================================================
#   PRECHEQUEO
# ============================================================
def prechequeo(scope, gen, canal_gen: int, canal_hidrofono: int) -> bool:
    print("\n🔎 Verificando equipos antes de empezar...\n")
    todo_bien = True

    print(f"Generador AFG1022 - canal de salida: CH{gen.canal}")
    if gen.output_enabled():
        print(f"  ✅ Salida CH{gen.canal} activada")
    else:
        print(f"  ❌ Salida CH{gen.canal} DESACTIVADA")
        todo_bien = False
    print(f"  Vpp configurado: {gen.get_amplitude():.3f} V")
    print(f"  Frecuencia actual: {gen.get_frequency_hz() / 1000:.3f} kHz")

    print("\nOsciloscopio TBS1000C:")
    for ch in (canal_gen, canal_hidrofono):
        activo = scope.is_channel_active(ch)
        print(f"  CH{ch}: {'✅ activado' if activo else '❌ DESACTIVADO'}")
        todo_bien = todo_bien and activo

    if todo_bien:
        # Captura de prueba: comprueba que hay trigger, señal y que no se satura
        try:
            scope.preparar_captura((canal_gen, canal_hidrofono))
            volt, sat = scope.capturar((canal_gen, canal_hidrofono))
            for ch, v in volt.items():
                vpp = float(v.max() - v.min())
                print(f"  CH{ch}: Vpp = {vpp:.4f} V en {len(v)} puntos")
                if vpp < 0.005:
                    print(f"  ⚠️  CH{ch} parece no tener señal")
                    todo_bien = False
            if sat:
                print("  ⚠️  Señal recortada (saturada): sube la escala V/div")
                todo_bien = False
        except Exception as e:
            print(f"  ❌ Falló la captura de prueba: {e}")
            todo_bien = False

    print()
    print("✅ Todo listo para empezar.\n" if todo_bien else "⚠️  Revisa los puntos marcados antes de continuar.\n")
    return todo_bien


# ============================================================
#   BARRIDO
# ============================================================
def barrido_acustico(scope, gen, canal_gen: int, canal_hidrofono: int,
                     freq_inicio_khz: float, freq_fin_khz: float, paso_khz: float,
                     segundos_estabilizacion: float, promedios: int, canales_guardar):
    """Barre la frecuencia y devuelve (frecuencias, tiempo, {canal: matriz N×M}, saturado, ajustes)."""
    total = int(round((freq_fin_khz - freq_inicio_khz) / paso_khz)) + 1
    canales = tuple(canales_guardar)

    print("=" * 60)
    print("BARRIDO ACÚSTICO")
    print("=" * 60)
    print(f"  De {freq_inicio_khz:.0f} kHz a {freq_fin_khz:.0f} kHz en pasos de {paso_khz:.0f} kHz ({total} puntos)")
    print(f"  Estabilización por paso: {segundos_estabilizacion:.2f} s, promedios: {promedios}")
    print(f"  Canales guardados: {', '.join(f'CH{c}' for c in canales)}")
    print("=" * 60 + "\n")

    tiempo = scope.preparar_captura(canales)     # escalado y ventana: UNA vez
    ajustes = scope.ajustes()

    freqs = np.zeros(total)
    ondas = {c: np.zeros((total, len(tiempo)), dtype=np.float32) for c in canales}
    saturado = np.zeros(total, dtype=bool)
    hechos = 0

    try:
        for i in range(total):
            freq = freq_inicio_khz + i * paso_khz
            gen.set_frequency_khz(freq)
            time.sleep(segundos_estabilizacion)

            volt, sat = scope.capturar(canales, promedios)
            freqs[i] = round(freq, 3)
            for c in canales:
                ondas[c][i] = volt[c]
            saturado[i] = sat
            hechos = i + 1

            vpp = {c: float(volt[c].max() - volt[c].min()) for c in canales}
            texto = ", ".join(f"Vpp_CH{c} = {v:.4f} V" for c, v in vpp.items())
            print(f"[{i + 1}/{total}] {freq:.2f} kHz -> {texto}" + ("  ⚠️ SATURADA" if sat else ""))
    except KeyboardInterrupt:
        print(f"\n⏹️  Barrido interrumpido en el punto {hechos}/{total}; se guardan los puntos medidos.")

    print("\n✅ Barrido finalizado.\n" if hechos == total else "\n")
    return (freqs[:hechos], tiempo, {c: m[:hechos] for c, m in ondas.items()},
            saturado[:hechos], ajustes)


# ============================================================
#   GUARDAR
# ============================================================
def guardar_resultados(base: str, freqs, tiempo, ondas, saturado, meta: dict, canal_gen, canal_hidrofono):
    if len(freqs) == 0:
        print("No hay datos, no se generan archivos.")
        return
    ruta_npz = f"{base}_waveforms.npz"
    arrays = {f"ch{c}": m for c, m in ondas.items()}
    np.savez_compressed(ruta_npz, freq_kHz=freqs, time=tiempo, saturado=saturado,
                        meta=json.dumps(meta), **arrays)
    print(f"💾 {len(freqs)} formas de onda guardadas en: {ruta_npz}")

    # CSV resumen en el mismo formato que la caracterización eléctrica (frecuencia, Vpp, ...)
    vpp = {c: m.max(axis=1) - m.min(axis=1) for c, m in ondas.items()}
    ruta_csv = f"{base}.csv"
    with open(ruta_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frecuencia_kHz"] + [f"vpp_ch{c}_V" for c in ondas] + ["saturado"])
        for i, fr in enumerate(freqs):
            w.writerow([fr] + [round(float(vpp[c][i]), 5) for c in ondas] + [int(saturado[i])])
    print(f"💾 Resumen guardado en: {ruta_csv}")

    if canal_hidrofono in vpp:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.plot(freqs, vpp[canal_hidrofono] * 1000, color="tab:green")
        ax.set_xlabel("Frecuencia (kHz)")
        ax.set_ylabel(f"Vpp hidrófono, CH{canal_hidrofono} (mV)")
        ax.grid(True, linestyle="--", linewidth=0.5, alpha=0.4)
        i_max = int(np.argmax(vpp[canal_hidrofono]))
        ax.axvline(freqs[i_max], color="black", linestyle=":", alpha=0.8)
        ax.annotate(f"{freqs[i_max]:.1f} kHz", xy=(freqs[i_max], vpp[canal_hidrofono][i_max] * 1000),
                    xytext=(5, -12), textcoords="offset points", fontsize=8)
        ax.set_title(f"Barrido acústico - {os.path.basename(base)}")
        fig.tight_layout()
        ruta_png = f"{base}.png"
        fig.savefig(ruta_png, dpi=150)
        plt.close(fig)
        print(f"💾 Gráfica guardada en: {ruta_png}")


# ============================================================
#   MAIN
# ============================================================
if __name__ == "__main__":
    SIMULAR = "--sim" in sys.argv

    # Puertos: "auto" busca por *IDN? (el orden usbtmc0/usbtmc1 cambia entre sesiones)
    PUERTO_OSCILOSCOPIO = "auto"
    PUERTO_GENERADOR = "auto"

    CANAL_GENERADOR_SALIDA = 1   # canal físico del AFG1022 que excita el elemento
    CANAL_SCOPE_GEN = 1          # osciloscopio: salida del generador (referencia / trigger)
    CANAL_SCOPE_HIDROFONO = 2    # osciloscopio: hidrófono
    CANALES_GUARDAR = (1, 2)     # canales cuya forma de onda se guarda; (2,) = solo hidrófono

    # Mismo rango que la caracterización eléctrica
    FREQ_INICIO_KHZ = 100
    FREQ_FIN_KHZ = 600
    PASO_KHZ = 1
    SEGUNDOS_ESTABILIZACION = 0.3   # el hidrófono y el tanque tardan más que el circuito eléctrico
    PROMEDIOS = 4                   # promedios hechos por el osciloscopio (1 = sin promediar)

    if SIMULAR:
        gen = GeneradorSim()
        scope = ScopeSim(gen)
        SEGUNDOS_ESTABILIZACION = 0
    else:
        if PUERTO_OSCILOSCOPIO == "auto":
            PUERTO_OSCILOSCOPIO = buscar_usbtmc("TBS") or "/dev/usbtmc0"
        if PUERTO_GENERADOR == "auto":
            PUERTO_GENERADOR = buscar_usbtmc("AFG") or "/dev/usbtmc1"
        scope = ScopeWaveform(PUERTO_OSCILOSCOPIO)
        gen = AFG1022(PUERTO_GENERADOR, canal=CANAL_GENERADOR_SALIDA)

    if scope.connect() and gen.connect():
        piezo_id = None
        seguir = True

        while seguir:
            if piezo_id is None:
                piezo_id = solicitar_identificador_piezo()

            if prechequeo(scope, gen, CANAL_SCOPE_GEN, CANAL_SCOPE_HIDROFONO):
                freqs, tiempo, ondas, sat, ajustes = barrido_acustico(
                    scope, gen, CANAL_SCOPE_GEN, CANAL_SCOPE_HIDROFONO,
                    FREQ_INICIO_KHZ, FREQ_FIN_KHZ, PASO_KHZ, SEGUNDOS_ESTABILIZACION,
                    PROMEDIOS, CANALES_GUARDAR,
                )
                meta = {
                    "elemento": piezo_id,
                    "fecha": datetime.now().isoformat(timespec="seconds"),
                    "freq_inicio_kHz": FREQ_INICIO_KHZ, "freq_fin_kHz": FREQ_FIN_KHZ, "paso_kHz": PASO_KHZ,
                    "estabilizacion_s": SEGUNDOS_ESTABILIZACION, "promedios": PROMEDIOS,
                    "canal_generador": CANAL_SCOPE_GEN, "canal_hidrofono": CANAL_SCOPE_HIDROFONO,
                    "vpp_generador_configurado_V": gen.get_amplitude(),
                    "osciloscopio": ajustes,
                    "simulado": SIMULAR,
                }
                base = f"barrido_acustico_{piezo_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                guardar_resultados(base, freqs, tiempo, ondas, sat, meta,
                                   CANAL_SCOPE_GEN, CANAL_SCOPE_HIDROFONO)
            else:
                print("No se realizó el barrido. Revisa los puntos marcados arriba.")

            respuesta = input(
                "\n¿Qué deseas hacer? [r] repetir barrido / [n] nuevo elemento / [s] salir > "
            ).strip().lower()

            if respuesta == "s":
                seguir = False
            elif respuesta == "n":
                piezo_id = None

        scope.disconnect()
        gen.disconnect()
    else:
        print("No se pudo conectar a uno de los dos equipos. Revisa los puertos y permisos.")
