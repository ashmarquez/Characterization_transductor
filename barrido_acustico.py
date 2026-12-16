"""
Barrido acústico de un elemento piezoeléctrico individual
=========================================================
Igual que caracterizacion_piezo.py (mismo flujo, mismo generador, mismos
parámetros de barrido), pero en lugar de medir la impedancia eléctrica mide la
señal ACÚSTICA y guarda la FORMA DE ONDA COMPLETA en cada frecuencia, como hace
scanner_tank_control (CURVe? binario, ventana centrada en la pantalla,
escalado en voltios, .npz).

Conexión:
    - Generador AFG1022  -> elemento que emite (el generador va en modo burst)
    - Un canal del osciloscopio -> señal del GENERADOR de funciones (voltios; referencia / trigger)
    - El otro canal             -> señal ACÚSTICA (elemento receptor; milivoltios)
  Cuál es cuál se fija en CANAL_SCOPE_GEN / CANAL_SCOPE_ACUSTICO (al final del archivo).
  El prechequeo guarda graficas/prechequeo_captura.png con las dos ondas para comprobarlo a ojo.

El canal acústico empieza con el ruido eléctrico (el burst del generador, idéntico al
del canal del generador) y después llega la señal acústica. Para medirla,
graficar_barrido_acustico.py mide cuánto dura el burst en el canal del generador, descarta
ese mismo tramo del canal acústico y da el Vpp de lo que queda.

Flujo:
    1. Se pide el identificador del elemento
    2. Prechequeo de ambos equipos (incluye una captura de prueba)
    3. Se recorre la frecuencia (por defecto 100-600 kHz, paso 1 kHz); en cada
       paso se espera, se hace UNA adquisición y se transfieren los dos canales
    4. Se guardan:
         barrido_acustico_<id>_<fecha>_waveforms.npz   formas de onda completas
         barrido_acustico_<id>_<fecha>.csv             tabla: frecuencia, Vpp acústico, Vpp generador, ...
         graficas/barrido_acustico_<id>_<fecha>.png    gráfica acústica (como la eléctrica)
         graficas/..._onda.png                         una onda con el tramo eléctrico/acústico marcado
    5. Se pregunta si repetir, evaluar otro elemento o salir

Contenido del .npz (mismo criterio que el scanner tank):
    freq_kHz   (N,)      frecuencia de cada punto
    time       (M,)      eje de tiempos en s (igual para todos los puntos)
    ch1, ch2   (N, M)    tensión en V, float32
    saturado   (N,)      True si el tramo acústico llegó al fondo de escala del ADC (señal recortada)
    meta       JSON      ajustes del osciloscopio y del barrido

IMPORTANTE: durante el barrido NO se debe tocar la escala vertical, la base de
tiempos ni el trigger del osciloscopio: el escalado se lee una sola vez al
empezar. Se transfiere TODO el registro del osciloscopio (no solo lo visible en pantalla), que
debe abarcar el burst eléctrico Y la llegada acústica completa: el prechequeo imprime cuántos µs
cubre y avisa si el trigger (t = 0) queda fuera.

Uso:
    python barrido_acustico.py           # con equipos
    python barrido_acustico.py --sim     # simulador, sin equipos
    python graficar_barrido_acustico.py  # recalcular tabla/gráficas de un .npz
"""

import csv
import glob
import json
import os
import re
import signal
import sys
import time
from datetime import datetime

import numpy as np

from caracterizacion_piezo import TektronixScope, AFG1022, solicitar_identificador_piezo
from graficar_barrido_acustico import procesar_barrido, separar_electrico_acustico


# ============================================================
#   OSCILOSCOPIO con transferencia de forma de onda
# ============================================================
class ScopeWaveform(TektronixScope):
    """TektronixScope + adquisición de la forma de onda completa."""

    # "registro": se transfiere TODO el registro del osciloscopio (hasta 20000 puntos), que incluye el
    #             burst del generador aunque la pantalla esté desplazada y no lo muestre. Es lo necesario aquí.
    # "pantalla": solo lo que se ve en las 10 divisiones (puede dejar fuera el burst si se mueve la posición horizontal)
    VENTANA = "registro"
    PUNTOS = None          # tope de puntos por canal (None = sin tope); si es menor, se centra en la pantalla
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
                n_pantalla = int(round(10.0 * pre['hscale'] / pre['xincr']))
                n_base = pre['n_registro'] if self.VENTANA == "registro" else min(n_pantalla, pre['n_registro'])
                n = min(n_base, self.PUNTOS or n_base)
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
        osciloscopio no dispara lanza TimeoutError. Devuelve ({canal: voltios}, {canal: máscara de
        muestras recortadas por el ADC}).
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
            volt, recorte = {}, {}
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
                recorte[canal] = np.abs(crudo) >= self.SATURACION_ADC
        finally:
            # Dejar el osciloscopio en marcha libre para que el panel siga funcionando
            self._write('ACQuire:STOPAfter RUNSTop')
            self._write('ACQuire:STATE RUN')
        return volt, recorte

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


def procesos_usando(ruta: str):
    """[(pid, comando)] de OTROS procesos que tienen abierto el dispositivo `ruta`.

    Dos programas hablando con el mismo osciloscopio se mezclan las respuestas (la GUI del scanner
    tank, por ejemplo, lo consulta continuamente con su vista en vivo) y las consultas fallan.
    """
    usando = {}
    for enlace in glob.glob('/proc/[0-9]*/fd/*'):
        try:
            if os.readlink(enlace) != ruta:
                continue
            pid = int(enlace.split('/')[2])
            if pid == os.getpid() or pid in usando:
                continue
            with open(f'/proc/{pid}/cmdline', 'rb') as f:
                usando[pid] = f.read().replace(b'\0', b' ').decode(errors='ignore').strip()
        except OSError:
            continue
    return sorted(usando.items())


def leer_burst(gen):
    """(burst_activo, n_ciclos) del generador; (None, None) si no responde. Solo lectura."""
    if hasattr(gen, "leer_burst"):
        return gen.leer_burst()
    try:
        c = gen.canal
        gen._write(f"SOURce{c}:BURSt:STATe?")
        time.sleep(0.2)
        activo = gen._read().strip() in ("1", "ON")
        ciclos = None
        if activo:
            gen._write(f"SOURce{c}:BURSt:NCYCles?")
            time.sleep(0.2)
            ciclos = int(float(gen._read()))
        return activo, ciclos
    except (OSError, ValueError):
        return None, None


def equipos_libres() -> bool:
    """Avisa y devuelve False si otro programa tiene abierto el osciloscopio o el generador."""
    libres = True
    for ruta in sorted(glob.glob('/dev/usbtmc*')):
        for pid, cmd in procesos_usando(ruta):
            if libres:
                print("\n❌ Otro programa está usando los equipos; los dos se mezclarían las respuestas:")
            libres = False
            print(f"   {ruta}: PID {pid}  {cmd[:90]}")
    if not libres:
        print("   Ciérralo (o desconecta el hardware en él) y vuelve a ejecutar este script.\n")
    return libres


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

    def leer_burst(self): return True, 5
    def output_enabled(self): return True
    def get_amplitude(self): return 10.4
    def get_frequency_hz(self): return self.freq_khz * 1000
    def set_frequency_khz(self, f): self.freq_khz = f
    def disconnect(self): pass


class ScopeSim(ScopeWaveform):
    """Osciloscopio simulado.

    CH1 = acústico: ruido eléctrico (copia pequeña del burst) y, 70 µs después, la señal acústica,
          con una resonancia en 270 kHz, seguida 45 µs después de un eco 1,5 veces MAYOR (que NO debe contar).
          CH2 = generador: burst de 5 ciclos y 10,4 Vpp.
    """
    XINCR = 20e-9
    T0 = -20e-6
    TOF = 70e-6
    CICLOS = 5

    def __init__(self, gen: GeneradorSim):
        super().__init__("sim")
        self.gen = gen
        self.PUNTOS = 7000                       # 140 µs
        self.rng = np.random.default_rng(0)

    def connect(self):
        self.is_connected = True
        print("✅ Osciloscopio SIMULADO")
        return True

    def is_channel_active(self, canal): return True

    def amp_acustica(self):
        """Vpp acústico real que el simulador pone en el canal acústico."""
        f = self.gen.freq_khz
        return 0.02 + 0.30 / (1 + ((f - 270) / 25) ** 2)

    def preparar_captura(self, canales):
        self.escalado = {c: {} for c in canales}
        self.ventana = {'start': 1, 'n': self.PUNTOS, 'xincr': self.XINCR, 'xzero': self.T0,
                        'hscale': 14e-6, 'hdelay': 0.0, 'n_registro': 20000}
        return np.arange(self.PUNTOS) * self.XINCR + self.T0

    def capturar(self, canales, promedios=1, timeout=None):
        t = np.arange(self.PUNTOS) * self.XINCR + self.T0
        f = self.gen.freq_khz * 1e3
        w = 2 * np.pi * f
        dur = self.CICLOS / f
        burst = ((t >= 0) & (t < dur)) * np.sin(w * t)
        llegada = ((t >= self.TOF) & (t < self.TOF + dur)) * np.sin(w * (t - self.TOF))
        eco = ((t >= self.TOF + 45e-6) & (t < self.TOF + 45e-6 + dur)) * np.sin(w * (t - self.TOF))  # reflexión tardía
        ruido = lambda s: s * self.rng.standard_normal(t.size)
        volt = {2: (5.2 * burst + ruido(0.002)).astype(np.float32),
                1: (0.075 * burst + self.amp_acustica() / 2 * (llegada + 1.5 * eco) + ruido(0.002)).astype(np.float32)}
        return {c: volt[c] for c in canales}, {c: np.zeros(t.size, dtype=bool) for c in canales}

    def ajustes(self): return {'idn': 'SIMULADO'}


def guardar_captura_prueba(t, volt, canal_acustico, canal_gen, carpeta="graficas"):
    """PNG con las dos ondas de la captura de prueba, para ver a ojo qué canal es cuál y dónde está el trigger."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(carpeta, exist_ok=True)
    fig, ejes = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    for eje, ch, nombre, color in ((ejes[0], canal_acustico, "acústico", "tab:blue"),
                                   (ejes[1], canal_gen, "generador", "tab:red")):
        eje.plot(t * 1e6, volt[ch], color=color, linewidth=0.8)
        eje.set_ylabel(f"CH{ch} {nombre} (V)\nVpp = {np.ptp(volt[ch]):.3f} V")
        eje.grid(True, linestyle="--", linewidth=0.5, alpha=0.4)
        if t[0] <= 0 <= t[-1]:
            eje.axvline(0, color="black", linestyle=":", alpha=0.7)
    ejes[1].set_xlabel("Tiempo respecto al trigger (µs); la línea punteada es t = 0")
    fig.tight_layout()
    ruta = os.path.join(carpeta, "prechequeo_captura.png")
    fig.savefig(ruta, dpi=120)
    plt.close(fig)
    print(f"  🖼️  Captura de prueba guardada en: {ruta}")


# ============================================================
#   PRECHEQUEO
# ============================================================
def prechequeo(scope, gen, canal_acustico: int, canal_gen: int, freq_min_khz: float = 100.0) -> bool:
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
    burst, ciclos = leer_burst(gen)
    if burst:
        print(f"  Modo burst: {ciclos} ciclos (dura {ciclos / freq_min_khz * 1e3:.1f} µs a {freq_min_khz:.0f} kHz)")
    elif burst is False:
        print("  Modo burst: desactivado (onda continua: no se puede separar el tramo eléctrico del acústico)")
    else:
        print("  Modo burst: no se pudo leer")

    print("\nOsciloscopio TBS1000C:")
    for ch, nombre in ((canal_acustico, "acústico"), (canal_gen, "generador")):
        activo = scope.is_channel_active(ch)
        print(f"  CH{ch} ({nombre}): {'✅ activado' if activo else '❌ DESACTIVADO'}")
        todo_bien = todo_bien and activo

    if todo_bien:
        # Captura de prueba: comprueba que hay trigger, señal, que no se satura y que la ventana sirve
        try:
            t = scope.preparar_captura((canal_acustico, canal_gen))
            print(f"  Ventana transferida: {len(t)} puntos, de {t[0] * 1e6:.1f} a {t[-1] * 1e6:.1f} µs "
                  f"({(t[-1] - t[0]) * 1e6:.1f} µs)")
            if burst and ciclos:
                dur_max_us = ciclos / freq_min_khz * 1e3
                span_us = (t[-1] - t[0]) * 1e6
                if dur_max_us >= 0.6 * span_us:
                    print(f"  ⚠️  A {freq_min_khz:.0f} kHz el burst ({dur_max_us:.1f} µs) casi llena la ventana "
                          f"({span_us:.1f} µs): no cabrá la señal acústica. Amplía la base de tiempos, "
                          f"sube la frecuencia inicial o baja los ciclos del burst.")
            volt, recorte = scope.capturar((canal_acustico, canal_gen))
            for ch, nombre in ((canal_acustico, "acústico"), (canal_gen, "generador")):
                vpp = float(np.ptp(volt[ch]))
                print(f"  CH{ch} ({nombre}): Vpp = {vpp:.4f} V")
                if vpp < 0.005:
                    print(f"  ⚠️  CH{ch} parece no tener señal")
                    todo_bien = False
            guardar_captura_prueba(t, volt, canal_acustico, canal_gen)
            if t[0] > 0:
                print(f"  ⚠️  El registro empieza en +{t[0] * 1e6:.1f} µs DESPUÉS del trigger: el inicio del burst del "
                      f"generador (t = 0) queda fuera y no se puede medir su duración. Mueve la posición horizontal "
                      f"del osciloscopio para que el registro incluya el trigger.")
            freq_khz = gen.get_frequency_hz() / 1000
            r = separar_electrico_acustico(t, volt[canal_acustico], volt[canal_gen], freq_khz)
            if r["valido"] and recorte[canal_acustico][r["i_on"]:r["i_off"] + 1].any():
                print("  ⚠️  El tramo ACÚSTICO llega al límite del ADC (señal recortada): sube V/div o baja "
                      "la posición vertical de ese canal.")
                todo_bien = False
            if r["valido"] and r["solape"]:
                print("  ⚠️  A esta frecuencia el burst eléctrico se solapa con la llegada acústica.")
            if r["valido"]:
                print(f"  Burst eléctrico: {r['duracion_electrica_us']:.1f} µs -> Vpp acústico "
                      f"(tras descartarlo) = {r['vpp_acustico'] * 1000:.2f} mV a {freq_khz:.0f} kHz")
            else:
                print(f"  ⚠️  No se puede separar el tramo eléctrico: {r['motivo']}")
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
def barrido_acustico(scope, gen, canal_acustico: int, canal_gen: int,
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

            volt, recorte = scope.capturar(canales, promedios)
            freqs[i] = round(freq, 3)
            for c in canales:
                ondas[c][i] = volt[c]
            hechos = i + 1

            r = separar_electrico_acustico(tiempo, volt[canal_acustico], volt[canal_gen], freq)
            sat = bool(r["valido"] and recorte[canal_acustico][r["i_on"]:r["i_off"] + 1].any())
            saturado[i] = sat
            ac = f"{r['vpp_acustico'] * 1000:.2f} mV" if r["valido"] else f"no válido ({r['motivo']})"
            print(f"[{i + 1}/{total}] {freq:.2f} kHz -> Vpp acústico (CH{canal_acustico}) = {ac}, "
                  f"Vpp generador (CH{canal_gen}) = {r['vpp_generador']:.3f} V"
                  + ("  ⚠️ ACÚSTICO RECORTADO" if sat else "")
                  + ("  (solape)" if r["solape"] else ""))
    except KeyboardInterrupt:
        print(f"\n⏹️  Barrido interrumpido en el punto {hechos}/{total}; se guardan los puntos medidos.")

    print("\n✅ Barrido finalizado.\n" if hechos == total else "\n")
    return (freqs[:hechos], tiempo, {c: m[:hechos] for c, m in ondas.items()},
            saturado[:hechos], ajustes)


# ============================================================
#   GUARDAR
# ============================================================
def guardar_resultados(base: str, freqs, tiempo, ondas, saturado, meta: dict, canal_acustico, canal_gen):
    if len(freqs) == 0:
        print("No hay datos, no se generan archivos.")
        return
    ruta_npz = f"{base}_waveforms.npz"
    arrays = {f"ch{c}": m for c, m in ondas.items()}
    np.savez_compressed(ruta_npz, freq_kHz=freqs, time=tiempo, saturado=saturado,
                        meta=json.dumps(meta), **arrays)
    print(f"💾 {len(freqs)} formas de onda guardadas en: {ruta_npz}")

    # Tabla por frecuencia (Vpp acústico, Vpp generador, ...) y gráficas
    if canal_acustico in ondas and canal_gen in ondas:
        procesar_barrido(freqs, tiempo, ondas[canal_acustico], ondas[canal_gen], f"{base}.csv")
    else:
        print("⚠️  No se guardaron los dos canales: no se puede calcular la tabla acústica.")


# ============================================================
#   MAIN
# ============================================================
def _parar_con_ctrl_z(signum, frame):
    """Ctrl+Z (SIGTSTP) para el barrido igual que Ctrl+C, en vez de suspenderlo.

    Un proceso suspendido sigue teniendo los equipos abiertos y bloquea el siguiente barrido.
    """
    raise KeyboardInterrupt


if __name__ == "__main__":
    if hasattr(signal, "SIGTSTP"):
        signal.signal(signal.SIGTSTP, _parar_con_ctrl_z)
    SIMULAR = "--sim" in sys.argv

    # Puertos: "auto" busca por *IDN? (el orden usbtmc0/usbtmc1 cambia entre sesiones)
    PUERTO_OSCILOSCOPIO = "auto"
    PUERTO_GENERADOR = "auto"

    CANAL_GENERADOR_SALIDA = 1   # canal físico del AFG1022 que excita el elemento
    CANAL_SCOPE_ACUSTICO = 1     # osciloscopio: señal acústica (hidrófono / elemento receptor)
    CANAL_SCOPE_GEN = 2          # osciloscopio: señal del generador de funciones
    CANALES_GUARDAR = (1, 2)     # hacen falta los dos para separar el tramo eléctrico del acústico

    # Mismo rango que la caracterización eléctrica
    FREQ_INICIO_KHZ = 100
    FREQ_FIN_KHZ = 600
    PASO_KHZ = 1
    SEGUNDOS_ESTABILIZACION = 0.3   # el tanque tarda más en estabilizarse que el circuito eléctrico
    PROMEDIOS = 4                   # promedios hechos por el osciloscopio (1 = sin promediar)

    if SIMULAR:
        gen = GeneradorSim()
        scope = ScopeSim(gen)
        SEGUNDOS_ESTABILIZACION = 0
    else:
        if not equipos_libres():
            sys.exit(1)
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

            if prechequeo(scope, gen, CANAL_SCOPE_ACUSTICO, CANAL_SCOPE_GEN, FREQ_INICIO_KHZ):
                freqs, tiempo, ondas, sat, ajustes = barrido_acustico(
                    scope, gen, CANAL_SCOPE_ACUSTICO, CANAL_SCOPE_GEN,
                    FREQ_INICIO_KHZ, FREQ_FIN_KHZ, PASO_KHZ, SEGUNDOS_ESTABILIZACION,
                    PROMEDIOS, CANALES_GUARDAR,
                )
                meta = {
                    "elemento": piezo_id,
                    "fecha": datetime.now().isoformat(timespec="seconds"),
                    "freq_inicio_kHz": FREQ_INICIO_KHZ, "freq_fin_kHz": FREQ_FIN_KHZ, "paso_kHz": PASO_KHZ,
                    "estabilizacion_s": SEGUNDOS_ESTABILIZACION, "promedios": PROMEDIOS,
                    "canal_acustico": CANAL_SCOPE_ACUSTICO, "canal_generador": CANAL_SCOPE_GEN,
                    "vpp_generador_configurado_V": gen.get_amplitude(),
                    "osciloscopio": ajustes,
                    "simulado": SIMULAR,
                }
                base = f"barrido_acustico_{piezo_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                guardar_resultados(base, freqs, tiempo, ondas, sat, meta,
                                   CANAL_SCOPE_ACUSTICO, CANAL_SCOPE_GEN)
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
