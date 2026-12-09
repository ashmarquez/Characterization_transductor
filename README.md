# Characterization Transductor

Conjunto de scripts para **caracterizar eléctricamente elementos piezoeléctricos y transductores** midiendo su impedancia y desfase en función de la frecuencia. La adquisición se hace controlando de forma conjunta un generador de funciones Tektronix AFG1022 y un osciloscopio Tektronix TBS1000C, ambos por USBTMC. Después, otros dos scripts procesan y grafican los datos.

Proyecto desarrollado en el contexto del TFM de Fuspine.

## Índice

1. [Visión general del flujo](#visión-general-del-flujo)
2. [Montaje experimental](#montaje-experimental)
3. [Requisitos e instalación](#requisitos-e-instalación)
4. [Estructura del proyecto](#estructura-del-proyecto)
5. [1. Adquisición: `caracterizacion_piezo.py`](#1-adquisición-caracterizacion_piezopy)
6. [2. Graficado individual: `graficar_caracterizacion.py`](#2-graficado-individual-graficar_caracterizacionpy)
7. [3. Resumen por transductor: `line_plot_array_transductor.py`](#3-resumen-por-transductor-line_plot_array_transductorpy)
8. [Cálculo de la impedancia](#cálculo-de-la-impedancia)
9. [Formatos de archivo](#formatos-de-archivo)
10. [Consejos y limitaciones](#consejos-y-limitaciones)

## Visión general del flujo

```
 Generador AFG1022 ──► [R serie] ──► Piezoeléctrico        (montaje)
        │                  │
      CH1 scope          CH2 scope

 caracterizacion_piezo.py          ──►  CSV por elemento (frecuencia, Vpp, desfase)
 graficar_caracterizacion.py       ──►  PNG: impedancia y desfase de UN elemento
 line_plot_array_transductor.py    ──►  CSV + PNG: media ± desv. estándar de TODOS
                                         los elementos de un transductor
```

## Montaje experimental

El generador excita al piezoeléctrico a través de una **resistencia en serie** (`R`, 1000 Ω por defecto en los scripts de graficado). El osciloscopio observa dos puntos del circuito:

| Canal del osciloscopio | Qué mide |
|---|---|
| CH1 (`CANAL_SCOPE_GEN`) | Tensión de salida del generador |
| CH2 (`CANAL_SCOPE_MEDIDA`) | Tensión de medida (caída en la resistencia serie) |

El cociente entre ambas tensiones y su desfase permiten estimar la impedancia del piezoeléctrico en cada frecuencia (ver [Cálculo de la impedancia](#cálculo-de-la-impedancia)).

> Si cambias el valor de la resistencia física, actualiza la constante `RESISTENCIA` en `graficar_caracterizacion.py` **y** en `line_plot_array_transductor.py`; de lo contrario la impedancia calculada será incorrecta.

## Requisitos e instalación

- Python >= 3.13
- [uv](https://docs.astral.sh/uv/) para la gestión del entorno
- Para adquirir datos: AFG1022, TBS1000C y acceso a los dispositivos `usbtmc` (Linux)
- Para graficar solo hace falta Python con `matplotlib` y `scipy` (no se necesitan los equipos)

```bash
uv sync
```

> Nota: `pyproject.toml` declara la dependencia `spicy`, pero el código importa `scipy` (`scipy.signal.find_peaks`). Si al graficar falla `import scipy`, instálalo con `uv add scipy`.

## Estructura del proyecto

| Ruta | Contenido |
|---|---|
| `caracterizacion_piezo.py` | Adquisición automática (barrido de frecuencia) |
| `graficar_caracterizacion.py` | Gráfica de un CSV individual |
| `line_plot_array_transductor.py` | Estadística y gráfica de una carpeta de CSV (un transductor) |
| `caracterizacion_*.csv` (raíz) | Barridos sueltos de elementos individuales |
| `caracterizacion_left_transducer/`, `caracterizacion_right_transducer/` | Un CSV por elemento de cada transductor |
| `caracterizacion_agua_*_transducer/` | Igual, medido en agua |
| `caracterizacion-piezo_solo/`, `primeras/` | Medidas de piezoeléctricos sueltos y primeras pruebas |
| `graficas/` | PNG generados por `graficar_caracterizacion.py` |

---

## 1. Adquisición: `caracterizacion_piezo.py`

Script interactivo de terminal que realiza el barrido de frecuencia y guarda un CSV por elemento.

```bash
uv run caracterizacion_piezo.py
```

### Conexión de los equipos

Revisa los puertos disponibles:

```bash
ls /dev/usbtmc*
```

Si no tienes permisos de lectura/escritura:

```bash
sudo chmod 666 /dev/usbtmcX
```

El orden (`usbtmc0`/`usbtmc1`) depende de cuál se conecte primero y puede cambiar entre sesiones; compruébalo antes de medir (el script imprime el `*IDN?` de cada equipo al conectar para que verifiques que no están cruzados).

### Parámetros configurables

Se editan al final del archivo, en el bloque `if __name__ == "__main__":`.

| Constante | Valor por defecto | Descripción |
|---|---|---|
| `PUERTO_OSCILOSCOPIO` | `/dev/usbtmc0` | Dispositivo USBTMC del osciloscopio |
| `PUERTO_GENERADOR` | `/dev/usbtmc1` | Dispositivo USBTMC del generador |
| `CANAL_GENERADOR_SALIDA` | `1` | Canal de salida físico del AFG1022 (1 o 2) |
| `CANAL_SCOPE_GEN` | `1` | Canal del osciloscopio conectado a la salida del generador |
| `CANAL_SCOPE_MEDIDA` | `2` | Canal del osciloscopio conectado a la resistencia/medida |
| `FREQ_INICIO_KHZ` | `100` | Frecuencia inicial del barrido (kHz) |
| `FREQ_FIN_KHZ` | `600` | Frecuencia final del barrido (kHz) |
| `PASO_KHZ` | `1` | Paso del barrido (kHz) |
| `SEGUNDOS_ESTABILIZACION` | `0.05` | Espera tras cambiar la frecuencia, antes de medir (s) |

Dentro de `barrido_automatico` también hay `num_mediciones = 5`: número de lecturas que se promedian en cada frecuencia.

El **Vpp y la forma de onda** del generador (sinusoidal) no los fija el script: se configuran manualmente en el equipo y el script solo cambia la frecuencia. El prechequeo muestra el Vpp configurado.

### Qué hace cada clase y función

**`TektronixScope`** — controlador del osciloscopio TBS1000C (comandos SCPI sobre `/dev/usbtmcX`).

- `connect()`: abre el dispositivo, envía `*IDN?` e imprime la identificación. Devuelve `True`/`False`.
- `is_channel_active(canal)`: consulta si un canal está visible/activado (`SELect:CHx?`).
- `measure_peak_to_peak(canal)`: pide al osciloscopio la medida inmediata **PK2PK** (tensión pico a pico, en V) del canal indicado.
- `measure_phase(canal_a, canal_b)`: pide la medida inmediata **PHASe** entre dos canales (en grados). El desfase es el del canal B respecto al A, tal como lo calcula el osciloscopio.
- `disconnect()`: cierra el dispositivo.

**`AFG1022`** — controlador del generador de funciones.

- `connect()`: igual que en el osciloscopio.
- `output_enabled()`: indica si la salida del canal elegido está activada.
- `get_amplitude()`: lee el Vpp configurado actualmente.
- `get_frequency_hz()`: lee la frecuencia actual en Hz.
- `set_frequency_khz(freq_khz)`: recibe kHz y envía la frecuencia en Hz al equipo.
- `disconnect()`: cierra el dispositivo.

**`prechequeo(scope, gen, canal_scope_gen, canal_scope_medida)`** — verificación previa al barrido. Comprueba:

1. Que la salida del generador esté activada.
2. Que ambos canales del osciloscopio estén activos.
3. Que cada canal tenga señal (Vpp > 5 mV, umbral `umbral_v`).

Imprime Vpp y frecuencia actuales y devuelve `True` solo si todo está correcto; si no, no se hace el barrido.

**`solicitar_identificador_piezo()`** — pide por teclado un identificador no vacío del elemento (por ejemplo `5`, `24P`...). Se usa en el nombre del CSV.

**`barrido_automatico(...)`** — núcleo de la adquisición. Para cada frecuencia entre `FREQ_INICIO_KHZ` y `FREQ_FIN_KHZ`:

1. Fija la frecuencia en el generador.
2. Espera `SEGUNDOS_ESTABILIZACION`.
3. Toma 5 lecturas de Vpp de CH1, Vpp de CH2 y desfase entre ambos.
4. **Calcula la media aritmética** de las 5 lecturas de cada magnitud (reduce el ruido de la medida).
5. Guarda el punto redondeado (frecuencia 3 decimales, Vpp 4 decimales, desfase 2 decimales).

El número de puntos es `(FREQ_FIN − FREQ_INICIO) / PASO + 1` (501 con los valores por defecto). Con ~15 comandos al osciloscopio por punto y esperas de 0,2 s por lectura, cada barrido completo tarda varios minutos.

**`guardar_csv(datos, ruta_salida)`** — escribe la lista de puntos a CSV. Si no se da ruta, usa un nombre con la fecha y hora. En el flujo normal el nombre es `caracterizacion_<id>_<AAAAMMDD>_<HHMMSS>.csv`.

### Flujo de uso

1. Conecta a ambos equipos (si falla alguno, el script termina).
2. Pide el identificador del piezoeléctrico.
3. Ejecuta el prechequeo; si falla, no mide y avisa.
4. Ejecuta el barrido y guarda el CSV.
5. Pregunta qué hacer: `r` repetir barrido con el mismo piezo, `n` evaluar uno nuevo (pide otro identificador), `s` salir.

---

## 2. Graficado individual: `graficar_caracterizacion.py`

Calcula y dibuja la impedancia y el desfase de un barrido.

```bash
uv run graficar_caracterizacion.py
```

Al arrancar permite elegir de forma interactiva una carpeta y un archivo CSV (o escribir la ruta completa), y al terminar pregunta si quieres graficar otro.

### Funciones

- `leer_csv(ruta)`: lee las cuatro columnas del CSV y devuelve listas de frecuencia, Vpp generador, Vpp medida y desfase.
- `calcular_impedancia(vpp_gen, vpp_med, resistencia)`: convierte Vpp a Vrms y calcula la impedancia (ver [Cálculo de la impedancia](#cálculo-de-la-impedancia)). Devuelve `NaN` si `vpp_med` es 0.
- `encontrar_picos(valores, frecuencias, min_separacion_khz=10)`: usa `scipy.signal.find_peaks` con una separación mínima de 10 puntos (10 kHz con paso de 1 kHz), ordena los máximos por **prominencia** (cuánto destaca cada pico sobre su entorno) y devuelve los **2 más prominentes**.
- `encontrar_valles(...)`: igual pero sobre la señal invertida, para localizar los **2 mínimos más prominentes**. Los mínimos de impedancia suelen asociarse a la resonancia en serie del piezoeléctrico; los máximos, a la antirresonancia.
- `graficar(...)`: genera la figura con doble eje Y (impedancia en kΩ a la izquierda, desfase en ° a la derecha, línea de referencia en 0°) y anota la frecuencia de los picos (azul) y valles (negro).

### Salida

Un PNG (150 dpi) en una subcarpeta `graficas/` junto al CSV de origen, con el mismo nombre base que el CSV.

---

## 3. Resumen por transductor: `line_plot_array_transductor.py`

Procesa todos los CSV de una carpeta (los elementos de un transductor, típicamente 32) y mide **cuánto se parecen entre sí**.

```bash
uv run line_plot_array_transductor.py
```

Cada transductor debe tener su propia carpeta con sus CSV dentro (por ejemplo `caracterizacion_left_transducer/`, `caracterizacion_right_transducer/`). El script permite elegir la carpeta y, al terminar, procesar otra.

### Funciones

- `calcular_impedancia(...)`, `encontrar_valles(...)`: iguales que en el script anterior.
- `elegir_carpeta()`: selección interactiva de la carpeta.
- `procesar_datos(carpeta)`: lee todos los CSV, calcula la impedancia de cada punto y agrupa los valores **por frecuencia**. Para cada frecuencia calcula:
  - **media** de impedancia y de desfase entre todos los elementos,
  - **desviación estándar muestral** (`statistics.stdev`; 0 si solo hay un elemento).
- `guardar_csv(...)`: exporta el resumen.
- `grafica(...)`: dibuja impedancia y desfase promedio, con una **banda sombreada de ± 1 desviación estándar**: banda estrecha = elementos uniformes, banda ancha = gran dispersión. Marca los 2 valles más prominentes de la impedancia media.

### Salida

En una subcarpeta `caracterizacion_transductor/` dentro de la carpeta del transductor:

- `<carpeta>_resumen.csv`
- `<carpeta>_impedancia_desfase.png`

---

## Cálculo de la impedancia

Implementado en `calcular_impedancia` (idéntico en ambos scripts de graficado):

```
V_gen_rms = Vpp_generador / (2·√2)
V_med_rms = Vpp_medida    / (2·√2)

Z = R · (V_gen_rms − V_med_rms) / V_med_rms
```

- La conversión Vpp → Vrms asume señal **sinusoidal** (`Vrms = Vpp / (2√2)`). Como Vpp aparece en numerador y denominador, el factor se cancela y el resultado es equivalente a `Z = R · (Vpp_gen − Vpp_med) / Vpp_med`.
- Es el esquema de un **divisor de tensión**: si `V_med` es la caída en la resistencia `R`, la corriente es `V_med/R` y la tensión en el piezoeléctrico es `V_gen − V_med`.
- Es una **estimación del módulo** en la que se restan tensiones escalarmente (no fasorialmente), es decir, **no se usa el desfase** en el cálculo; el desfase se grafica por separado. Para un módulo exacto habría que restar fasores (`|V_gen − V_med|` usando el ángulo medido).
- Si `Vpp_medida = 0`, la impedancia es `NaN`.
- La unidad de salida es Ω; en las gráficas se muestra en kΩ.

## Formatos de archivo

**CSV de adquisición** (`caracterizacion_<id>_<fecha>_<hora>.csv`), una fila por frecuencia:

| Columna | Unidad | Descripción |
|---|---|---|
| `frecuencia_kHz` | kHz | Frecuencia fijada en el generador |
| `vpp_generador_V` | V | Vpp medido en el canal del generador (media de 5 lecturas) |
| `vpp_medida_V` | V | Vpp medido en el canal de medida (media de 5 lecturas) |
| `desfase_deg` | ° | Desfase entre ambos canales (media de 5 lecturas) |

**CSV resumen** (`<carpeta>_resumen.csv`), una fila por frecuencia:

| Columna | Unidad | Descripción |
|---|---|---|
| `frecuencia_kHz` | kHz | Frecuencia |
| `impedancia_media_ohm` | Ω | Impedancia media de todos los elementos |
| `impedancia_std_ohm` | Ω | Desviación estándar entre elementos |
| `desfase_media_deg` | ° | Desfase medio |
| `desfase_std_deg` | ° | Desviación estándar del desfase |

## Consejos y limitaciones

- **Mismo montaje para todos los elementos** (misma resistencia, mismo Vpp, mismos cables): solo así la comparación entre elementos y el resumen por transductor son válidos.
- **Rango del osciloscopio:** deja la escala vertical y la base de tiempos en un valor adecuado para todo el barrido; si la señal sale de rango, las lecturas de Vpp serán erróneas (la tensión medida varía mucho cerca de la resonancia).
- **Estabilización:** 0,05 s es poco margen; si ves lecturas inestables o saltos entre puntos contiguos, aumenta `SEGUNDOS_ESTABILIZACION` o `num_mediciones`.
- **Todos los CSV de una carpeta deben compartir las mismas frecuencias** para que las estadísticas por frecuencia tengan sentido (los puntos se agrupan por el valor exacto de `frecuencia_kHz`).
- **No mezcles en una misma carpeta CSV de distintos transductores** ni archivos CSV que no sean de caracterización: el script de resumen procesa todos los `*.csv` que encuentre.
- Los resultados de impedancia son aproximados (ver notas del cálculo); sirven bien para localizar resonancias y comparar elementos, no como medida metrológica absoluta.
