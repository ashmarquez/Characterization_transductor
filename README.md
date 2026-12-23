# Characterization Transductor

Conjunto de scripts para **caracterizar eléctricamente elementos piezoeléctricos y transductores** midiendo su impedancia y desfase en función de la frecuencia. La adquisición se hace controlando de forma conjunta un generador de funciones Tektronix AFG1022 y un osciloscopio Tektronix TBS1000C, ambos por USBTMC. Después, otros dos scripts procesan y grafican los datos.

Incluye además un [**barrido acústico**](#4-barrido-acústico), que mide la señal que emite cada elemento a través del agua.

Proyecto desarrollado en el contexto del TFM de Fuspine.

## Índice

1. [Visión general del flujo](#visión-general-del-flujo)
2. [Montaje experimental](#montaje-experimental)
3. [Requisitos e instalación](#requisitos-e-instalación)
4. [Estructura del proyecto](#estructura-del-proyecto)
5. [1. Adquisición: `caracterizacion_piezo.py`](#1-adquisición-caracterizacion_piezopy)
6. [2. Graficado individual: `graficar_caracterizacion.py`](#2-graficado-individual-graficar_caracterizacionpy)
7. [3. Resumen por transductor: `line_plot_array_transductor.py`](#3-resumen-por-transductor-line_plot_array_transductorpy)
8. [4. Barrido acústico](#4-barrido-acústico)
9. [Cálculo de la impedancia](#cálculo-de-la-impedancia)
10. [Formatos de archivo](#formatos-de-archivo)
11. [Consejos y limitaciones](#consejos-y-limitaciones)

## Visión general del flujo

```
 Generador AFG1022 ──► [R serie] ──► Piezoeléctrico        (montaje)
        │                  │
      CH1 scope          CH2 scope

 caracterizacion_piezo.py          ──►  CSV por elemento (frecuencia, Vpp, desfase)
 graficar_caracterizacion.py       ──►  PNG: impedancia y desfase de UN elemento
 line_plot_array_transductor.py    ──►  CSV + PNG: media ± desv. estándar de TODOS
                                         los elementos de un transductor

 barrido_acustico.py               ──►  formas de onda + Vpp acústico por frecuencia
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
| `barrido_acustico.py` | Adquisición acústica con forma de onda completa |
| `graficar_barrido_acustico.py` | Análisis y gráficas del barrido acústico |
| `verificar_barrido_acustico.py` | Verificación del pico acústico |
| `barrido_acustico_*` (raíz y `caracterrizacion_pzt_epoxy_tugsteno/barrido_acustico/`) | Resultados de barridos acústicos |
| `caracterizacion_*.csv` (raíz) | Barridos sueltos de elementos individuales |
| `caracterizacion_left_transducer/`, `caracterizacion_right_transducer/` | Un CSV por elemento de cada transductor |
| `caracterizacion_agua_*_transducer/` | Igual, medido en agua |
| `caracterizacion-piezo_solo/`, `primeras/` | Medidas de piezoeléctricos sueltos y primeras pruebas |
| `graficas/` | PNG generados por los scripts de graficado |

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

## 4. Barrido acústico

La caracterización eléctrica (secciones 1 a 3) mide cómo se comporta el elemento **como carga eléctrica**. El barrido acústico mide lo que de verdad interesa de un transductor: **cuánta señal acústica produce a cada frecuencia**. Un elemento emite, un receptor (hidrófono u otro elemento) capta en el tanque, y se recorre la frecuencia guardando la forma de onda completa en cada punto.

| Script | Para qué sirve |
|---|---|
| `barrido_acustico.py` | Adquisición: barre la frecuencia, guarda las formas de onda y lanza el análisis |
| `graficar_barrido_acustico.py` | Análisis: separa el ruido eléctrico de la señal acústica, calcula la tabla y dibuja las gráficas |
| `verificar_barrido_acustico.py` | Control de calidad: comprueba si el pico es señal real o ruido |

```
 AFG1022 (burst) ──► elemento emisor  ))) agua )))  receptor
        │                                              │
   CH2 osciloscopio (referencia, voltios)     CH1 osciloscopio (acústica, mV)

 barrido_acustico.py             ──►  _waveforms.npz + CSV + 2 PNG
 graficar_barrido_acustico.py    ──►  recalcula CSV y PNG desde el .npz (sin equipos)
 verificar_barrido_acustico.py   ──►  _verificacion.csv + _verificacion.png
```

### 4.1 Idea de la medida

El generador trabaja en **modo burst**: en cada disparo emite unos pocos ciclos senoidales y calla. Eso permite separar en el tiempo dos cosas que llegan al canal del receptor:

1. **El ruido eléctrico (acoplamiento).** El burst se cuela eléctricamente en el receptor al instante, a la vez que sale del generador.
2. **La señal acústica.** Llega más tarde, porque el sonido tarda en cruzar el agua (tiempo de vuelo = distancia / velocidad del sonido, unos 1480 m/s; 10 cm son unos 68 µs).

```
 generador   ▮▮▮▮ ______________________________________
 receptor    ▮▮▮▮ ______________ ∿∿∿∿∿∿∿ _______ ∿∿ ____
             │eléctrico│guarda│  │acústica│        reflexiones
             (se descarta)        (se mide)        (no cuentan)
```

Con onda continua ambas cosas se superponen y no se pueden separar.

### 4.2 Montaje y ajustes previos (manuales)

**Conexiones**

| Equipo | Conexión |
|---|---|
| AFG1022, canal 1 | Elemento emisor (y una derivación a CH2 del osciloscopio) |
| Osciloscopio CH1 | Señal **acústica** del receptor (milivoltios) |
| Osciloscopio CH2 | Señal del **generador** (voltios) |

El reparto de canales se define en `CANAL_SCOPE_ACUSTICO` y `CANAL_SCOPE_GEN`, y queda guardado en el `.npz`.

**En el generador** (el script no lo configura, solo cambia la frecuencia):

- Forma de onda senoidal, con el Vpp deseado (los barridos del 15 al 19 de diciembre de 2026 usan 6 Vpp).
- Modo **burst** activado, con pocos ciclos. Más ciclos dejan que el elemento alcance más amplitud, pero alargan el tramo eléctrico y suben la frecuencia mínima utilizable.
- Salida activada.

**En el osciloscopio** (tampoco lo configura el script):

- **Trigger** en el canal del generador (CH2), que es una señal grande y limpia.
- **Base de tiempos y posición horizontal:** el registro debe incluir el trigger (t = 0), el burst completo y toda la llegada acústica.
- **Escala vertical del canal acústico:** lo bastante sensible para ver la señal (unos pocos mV/div), sin que la señal **acústica** se recorte. Que se recorte el ruido eléctrico no importa, porque se descarta.
- Ambos canales activados.

> **No toques la escala vertical, la base de tiempos ni el trigger durante el barrido.** El escalado se lee una sola vez al empezar; si lo cambias, los voltios calculados serán erróneos.

Mantén además fijos la posición y distancia entre emisor y receptor, el Vpp, los ciclos y los cables entre los elementos que quieras comparar.

### 4.3 Cómo ejecutarlo

```bash
ls /dev/usbtmc*                               # comprobar que se ven los equipos
sudo chmod 666 /dev/usbtmc*                   # si faltan permisos
uv run barrido_acustico.py                    # medida real
uv run barrido_acustico.py --sim              # simulador, sin equipos
```

Ejecuta el comando desde la carpeta donde quieras los resultados: los archivos se guardan en el **directorio actual**. El modo `--sim` genera datos ficticios (resonancia en 270 kHz) con la misma estructura de archivos; úsalo para probar el flujo y no los mezcles con medidas reales (sobrescribe además `graficas/prechequeo_captura.png`).

El flujo es:

1. Comprueba que **ningún otro programa** tenga abiertos los equipos (por ejemplo la GUI del scanner tank): dos programas a la vez mezclan las respuestas.
2. Localiza osciloscopio y generador **automáticamente** por su `*IDN?` (no importa el orden `usbtmc0`/`usbtmc1`).
3. Pide el identificador del elemento, por ejemplo `13%_1.48mm`. Se usa en los nombres de archivo, así que no uses `/`.
4. Ejecuta el **prechequeo**; si falla, no barre.
5. Barre la frecuencia, mostrando en cada punto el Vpp acústico y el del generador.
6. Guarda los resultados y genera las gráficas.
7. Pregunta: `r` repetir, `n` nuevo elemento, `s` salir.

**Para interrumpir:** `Ctrl+C` (o `Ctrl+Z`) durante el barrido lo detiene y **guarda los puntos ya medidos**. `Ctrl+Z` se trata igual para que el proceso no quede suspendido con los equipos abiertos.

#### El prechequeo

Comprueba la salida del generador, muestra Vpp, frecuencia y ciclos del burst, verifica que ambos canales estén activos y hace una **captura de prueba** con la frecuencia que tenga el generador en ese momento. Se detiene si:

- la salida está desactivada o falta un canal,
- algún canal tiene menos de 5 mV de pico a pico,
- la señal acústica llega al límite del conversor (recortada),
- no se puede separar el tramo eléctrico.

Además avisa (sin detener) si el burst casi llena la ventana a la frecuencia inicial, si el registro no incluye el trigger o si hay solape.

**Mira siempre `graficas/prechequeo_captura.png`** antes de dar por buena una tanda: muestra las dos ondas y permite ver a ojo si los canales están cruzados, dónde cae el trigger y si cabe la llegada acústica.

### 4.4 Parámetros del barrido

Se editan al final de `barrido_acustico.py`.

| Constante | Valor por defecto | Descripción |
|---|---|---|
| `PUERTO_OSCILOSCOPIO` / `PUERTO_GENERADOR` | `"auto"` | Detección por `*IDN?`; se puede fijar una ruta `/dev/usbtmcX` |
| `CANAL_GENERADOR_SALIDA` | `1` | Canal de salida del AFG1022 |
| `CANAL_SCOPE_ACUSTICO` | `1` | Canal del osciloscopio con la señal acústica |
| `CANAL_SCOPE_GEN` | `2` | Canal del osciloscopio con la señal del generador |
| `CANALES_GUARDAR` | `(1, 2)` | Canales que se guardan; hacen falta los dos |
| `FREQ_INICIO_KHZ` / `FREQ_FIN_KHZ` | `100` / `600` | Rango del barrido (kHz) |
| `PASO_KHZ` | `1` | Paso (kHz); con los valores por defecto son 501 puntos |
| `SEGUNDOS_ESTABILIZACION` | `0.3` | Espera tras cambiar de frecuencia (el tanque tarda más que el circuito) |
| `PROMEDIOS` | `4` | Adquisiciones que promedia el osciloscopio (1 = sin promediar) |

Un barrido completo tarda varios minutos. Si solo interesa la zona de una resonancia, estrecha el rango (por ejemplo 378 a 412 kHz).

### 4.5 Cómo funciona la adquisición

Para cada frecuencia:

1. Fija la frecuencia en el generador y espera `SEGUNDOS_ESTABILIZACION`.
2. Lanza **una sola adquisición** (`STOPAfter SEQuence`) y espera a que el osciloscopio confirme que ha terminado. Si no dispara, da un error de *timeout*.
3. Transfiere **los dos canales de ese mismo registro** con `CURVe?` en binario (8 bits), así que ambos corresponden al mismo disparo.
4. Convierte a voltios: `V = (crudo − YOFf) · YMUlt + YZEro`.
5. Marca el punto como recortado si, dentro del tramo acústico, alguna muestra cruda llega a ±126 (el máximo es ±127).

Se transfiere **todo el registro** del osciloscopio, no solo lo visible en pantalla, para no perder el burst aunque se desplace la vista (en los datos actuales, 2000 puntos por canal). Al terminar cada captura el osciloscopio vuelve a marcha libre.

Las clases nuevas son `ScopeWaveform` (amplía `TektronixScope` con la captura de formas de onda), y `GeneradorSim` / `ScopeSim` para el simulador. El generador se controla con la misma clase `AFG1022` de la caracterización eléctrica.

### 4.6 Cómo se calcula el Vpp acústico

Lo hace `separar_electrico_acustico`, frecuencia a frecuencia:

1. **Duración del burst.** En el canal del generador, del primer al último punto que supera el 15 % de su pico (`UMBRAL_BURST`).
2. **Descarte eléctrico.** Del canal acústico se ignora todo hasta el final del burst más **1 periodo** de guarda (`GUARDA_CICLOS`).
3. **Ruido.** En lo que queda se estima la desviación típica de forma robusta (`1,4826 · mediana(|x|)`), que apenas se ve afectada por la propia señal.
4. **Detección.** Hay señal si el pico es al menos **6 veces** ese ruido (`SNR_MINIMA`). Si no, se anota el pico a pico del tramo como suelo de ruido y `detectada = 0`.
5. **Inicio de la señal.** Primer punto que supera el 10 % del pico (`UMBRAL_ACUSTICO`) y al menos 5 veces el ruido, con un tope del 50 % del pico.
6. **Ventana de medida.** Desde ese inicio, la duración del burst más **3 periodos** (`MARGEN_FIN_CICLOS`), porque un elemento resonante sigue sonando. Las reflexiones posteriores no cuentan.
7. **Resultado.** `vpp_acustico = máximo − mínimo` en la ventana, y `ganancia = vpp_acustico / vpp_generador`.

Un punto se marca como **no válido** (`valido = 0`) si el generador no tiene señal, sigue activo al final de la ventana (onda continua o ventana corta), el burst dura menos de 2 periodos o no queda ventana tras descartarlo.

#### Solape, puntos sueltos y recorte

- **Solape (`solape = 1`).** A frecuencias bajas los periodos son largos, el burst dura más y el tramo descartado puede pisar la llegada acústica. Se detecta porque la señal ya está en marcha al acabar la guarda, o porque la zona descartada alcanza el tiempo de llegada mediano (estimado con las frecuencias donde la separación es clara). Para medir más abajo: menos ciclos o más distancia.
- **Puntos sueltos.** Un solape aislado fuera de la zona baja suele ser un *glitch*. En la gráfica se **interpola** entre sus vecinos y se marca con un círculo; el CSV conserva el valor medido.
- **Recorte (`saturado = 1`).** Para el CSV se exige una **cima o un fondo planos**: varias muestras seguidas (al menos 4, o el 10 % del periodo) en el extremo global. Así, un máximo que simplemente se repite por la cuantización no cuenta. La variable `saturado` del `.npz` usa el otro criterio (límite del conversor durante la adquisición), por lo que pueden no coincidir.

### 4.7 Archivos generados

Nombre base: `barrido_acustico_<id>_<AAAAMMDD>_<HHMMSS>`.

| Archivo | Contenido |
|---|---|
| `<base>_waveforms.npz` | **Dato original:** todas las formas de onda. Con él se puede recalcular todo lo demás |
| `<base>.csv` | Tabla con una fila por frecuencia |
| `graficas/<base>.png` | Vpp acústico frente a frecuencia |
| `graficas/<base>_onda.png` | La onda de mayor señal, con los tramos marcados |
| `graficas/prechequeo_captura.png` | Captura de prueba (se sobrescribe cada vez) |

**Contenido del `.npz`**

| Clave | Forma | Descripción |
|---|---|---|
| `freq_kHz` | (N,) | Frecuencia de cada punto |
| `time` | (M,) | Tiempo en s respecto al trigger (común a todos los puntos) |
| `ch1`, `ch2` | (N, M) | Tensión en V (`float32`) |
| `saturado` | (N,) | Recorte del conversor en el tramo acústico |
| `meta` | texto JSON | Elemento, fecha, rango, promedios, canales, Vpp configurado, trigger, V/div |

```python
import json, numpy as np
d = np.load("barrido_acustico_<id>_<fecha>_waveforms.npz")
meta = json.loads(str(d["meta"]))
t, freqs = d["time"], d["freq_kHz"]
acustico = d[f"ch{meta['canal_acustico']}"]   # acustico[i] es la onda a freqs[i]
```

**Columnas del CSV**

| Columna | Unidad | Descripción |
|---|---|---|
| `frecuencia_kHz` | kHz | Frecuencia excitada |
| `vpp_acustico_V` | V | Pico a pico en la ventana acústica (**resultado principal**) |
| `vpp_generador_V` | V | Pico a pico del canal del generador |
| `ganancia` | - | `vpp_acustico / vpp_generador` |
| `vpp_ch1_total_V` | V | Pico a pico de todo el registro del canal **acústico**, incluido el ruido eléctrico (el nombre dice `ch1` aunque cambies de canal) |
| `duracion_electrica_us` | µs | Duración medida del burst |
| `vpp_ruido_V` | V | Ruido del canal acústico antes del burst |
| `detectada` | 0/1 | Hay señal acústica sobre el ruido |
| `solape` | 0/1 | El burst eléctrico pisa la llegada acústica |
| `saturado` | 0/1 | Tramo acústico recortado |
| `valido` | 0/1 | Se pudo separar el tramo eléctrico |

Las celdas vacías significan que no se pudo calcular el valor.

### 4.8 Recalcular y graficar: `graficar_barrido_acustico.py`

```bash
uv run graficar_barrido_acustico.py
```

Lista los barridos que hay bajo la carpeta actual y pide un título opcional:

- si eliges un **`.npz`**, recalcula la tabla y las dos gráficas (**sobrescribe** el CSV y los PNG),
- si eliges un **`.csv`**, solo redibuja la gráfica principal.

Para probar otros criterios de separación, cambia las constantes del principio del archivo y reprocesa el `.npz`: no hace falta volver a medir.

**Cómo leer la gráfica principal**

| Elemento | Significado |
|---|---|
| Línea azul | Vpp acústico (en mV, o en V si llega a 1 V) |
| Zona gris | Frecuencias bajas con solape: **no fiables** |
| Punto rojo grande | Máximo entre las frecuencias fiables |
| Banda naranja | Meseta del máximo: zona continua con al menos el 98 % del máximo, con su centro |
| Puntos rojos pequeños | Tramo acústico recortado: sube V/div y repite |
| Círculos grises | Puntos sueltos interpolados |

La **meseta** es más informativa que el máximo puntual: con el ruido y la cuantización, el máximo exacto puede moverse varios kHz entre repeticiones.

En la gráfica `_onda.png` comprueba que el tramo gris cubre todo el acoplamiento eléctrico y que el verde empieza donde empieza la señal acústica.

### 4.9 Verificar el pico: `verificar_barrido_acustico.py`

El Vpp (máximo menos mínimo) suma **todo** el ruido de banda ancha, así que con señales de pocos mV puede inflar la curva. Este script usa la misma ventana acústica, pero mide solo la componente **a la frecuencia de excitación** (una DFT de un solo punto, como un amplificador *lock-in*).

```bash
uv run verificar_barrido_acustico.py ruta/al/barrido_..._waveforms.npz
uv run verificar_barrido_acustico.py          # elegir de una lista
```

No modifica el CSV ni las gráficas existentes. Genera junto al `.npz` un `_verificacion.csv` (`frecuencia_kHz`, `vpp_acustico_V`, `amplitud_filtrada_Vpp_V`, `ruido_a_f_Vpp_V`) y `graficas/<base>_verificacion.png` con las tres curvas.

| Qué se ve | Interpretación |
|---|---|
| La curva filtrada mantiene el pico, muy por encima del piso de ruido | El pico es real |
| El Vpp tiene un pico y la curva filtrada no | Era ruido |
| El máximo cae en el borde del rango | El pico real puede estar fuera: amplía el barrido |

La amplitud filtrada no tiene por qué coincidir con el Vpp: la ventana incluye el arranque y la cola de la señal, donde la amplitud es menor, y eso baja el valor filtrado. Compara la **forma** de las curvas.

### 4.10 Problemas frecuentes

| Síntoma | Causa probable y solución |
|---|---|
| "Otro programa está usando los equipos" | Cierra la GUI del scanner tank u otro script (el mensaje da el PID) |
| `El osciloscopio no terminó la adquisición` | No hay trigger: revisa fuente, nivel y que la salida del generador esté activada |
| `el generador sigue activo al final de la ventana` | Burst desactivado, o ventana demasiado corta |
| `el burst ocupa casi toda la ventana` | Amplía la base de tiempos, sube `FREQ_INICIO_KHZ` o baja los ciclos |
| `sin señal acústica sobre el ruido` | Revisa alineación del receptor, V/div y ventana temporal |
| Zona gris ancha a frecuencias bajas | Menos ciclos en el burst o más distancia |
| Tramo acústico recortado | Sube V/div del canal acústico y repite |
| `Transferencia CURVe? truncada` | Fallo de comunicación USB: repite, y si persiste reconecta el osciloscopio |

### 4.11 Limitaciones

- El resultado es **tensión en el receptor**, no presión acústica: sin un hidrófono calibrado solo sirve para comparar elementos medidos con el mismo montaje y receptor.
- La curva incluye la respuesta en frecuencia del **receptor** y del tanque, no solo la del emisor.
- Un burst corto no llega al régimen permanente en resonancias muy agudas, así que la amplitud depende del número de ciclos.
- Con 8 bits de resolución y señales de pocos mV, la cuantización se nota; usa la escala vertical más sensible que no recorte.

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
