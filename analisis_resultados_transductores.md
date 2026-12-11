# Análisis de resultados: caracterización eléctrica de los transductores *left* y *right* en aire y en agua

## 1. Objetivo

Este documento analiza la respuesta eléctrica (módulo de impedancia y desfase en función de la frecuencia) de los **32 elementos piezoeléctricos** de cada uno de los dos transductores del array, denominados *left* y *right*. Cada transductor se midió en dos condiciones de carga:

- **Aire**: el elemento vibra prácticamente sin carga acústica. Es la referencia de la respuesta propia del elemento montado.
- **Agua**: el elemento radia a un medio de impedancia acústica parecida a la del tejido. Es la condición más cercana a la de uso.

Se buscan tres cosas: identificar las frecuencias de resonancia del conjunto, valorar **cuánto se parecen los elementos entre sí** (uniformidad del array) y explicar **qué cambia al cargar el transductor con agua**.

## 2. Montaje y método de medida

Cada elemento se midió **individualmente** con el mismo montaje:

```
 Generador AFG1022 ──► R = 1 kΩ ──► Elemento piezoeléctrico ──► GND
        │                 │
     CH1 osc.          CH2 osc.
```

- El generador da una señal sinusoidal de unos **10,4 Vpp**, y se hace un **barrido de 100 a 600 kHz en pasos de 1 kHz** (501 puntos).
- En cada frecuencia, el osciloscopio TBS1000C toma 5 lecturas de Vpp en CH1 y CH2 y del desfase entre ambos canales, y se guarda su media.
- La impedancia se estima como un divisor de tensión:

  $$|Z| \approx R\,\frac{V_{gen}-V_{med}}{V_{med}}$$

- Para cada transductor y condición se calcula la **media y la desviación estándar entre los 32 elementos en cada frecuencia**. En las gráficas, la línea es la media y la banda sombreada es ±1σ.

**Cómo leer el desfase.** El desfase es el de la corriente del circuito, vista en la resistencia, respecto a la tensión del generador. Por eso:

- **Desfase negativo**: el elemento se comporta como un condensador (comportamiento capacitivo).
- **Desfase positivo**: el elemento se comporta de forma inductiva. Esto solo ocurre **entre la resonancia y la antirresonancia** de un piezoeléctrico con poca amortiguación.
- **Cruce por 0°**: el circuito es puramente resistivo, cosa que pasa cerca de las frecuencias de resonancia.

El ángulo medido es el del circuito completo (R + piezo), no el del piezo solo, así que es menor en magnitud que el desfase intrínseco del elemento. Aun así sirve para comparar.

### Datos analizados

| Conjunto | Carpeta | Elementos | Fechas de medida |
|---|---|---|---|
| Left – aire | `caracterizacion_left_transducer/` | 32 | jul–sep 2026; elemento 12 sustituido (12NEW) el 02/12/2026 |
| Right – aire | `caracterizacion_right_transducer/` | 32 | jul 2026 |
| Left – agua | `caracterizacion_agua_left_transducer/` | **31** (falta el 12) | oct 2026 |
| Right – agua | `caracterizacion_agua_right_transducer/` | 32 | oct 2026 |

> **Elemento 12 del transductor left.** En la medida del 08/09/2026 (`Piezo dañado/caracterizacion_12_20260908_150643.png`) aparece una curva puramente capacitiva, sin resonancia y con el desfase siempre entre −90° y −60°. Es la firma de un elemento despegado, fracturado o con una conexión abierta. Por eso no está en la medida en agua. Más tarde se sustituyó (12NEW) y el nuevo elemento muestra en aire una respuesta normal (fr = 267 kHz, fa = 318 kHz), dentro de la población.

Además de las curvas medias, para este análisis se ha extraído de cada CSV individual:

| Parámetro | Definición |
|---|---|
| **fr** | Frecuencia del mínimo de \|Z\| entre 200 y 300 kHz (resonancia serie) |
| **fa** | Frecuencia del máximo de \|Z\| tras fr (antirresonancia, resonancia paralelo) |
| **Zmin, Zmax** | \|Z\| en fr y en fa |
| **Zmax/Zmin** | Relación dinámica: cuanto mayor, más "viva" (menos amortiguada) es la resonancia |
| **k_eff** | Coeficiente de acoplamiento efectivo, $k_{eff}=\sqrt{1-(f_r/f_a)^2}$ |
| **Q_a** | Factor de calidad aproximado de la antirresonancia: fa / ancho de banda a Zmax/√2 |
| **φmax** | Desfase máximo en la zona de resonancia (250–350 kHz) |
| **f2** | Mínimo secundario de \|Z\| (380–420 kHz) |

## 3. Resultados

### 3.1 Curvas medias

| | Aire | Agua |
|---|---|---|
| **Left** | ![left aire](caracterizacion_left_transducer/caracterizacion_transductor/caracterizacion_left_transducer_impedancia_desfase.png) | ![left agua](caracterizacion_agua_left_transducer/caracterizacion_transductor/caracterizacion_agua_left_transducer_impedancia_desfase.png) |
| **Right** | ![right aire](caracterizacion_right_transducer/caracterizacion_transductor/caracterizacion_negro_transductor_impedancia_desfase.png) | ![right agua](caracterizacion_agua_right_transducer/caracterizacion_transductor/caracterizacion_agua_right_transducer_impedancia_desfase.png) |

*(El resumen del transductor right en aire está guardado como `caracterizacion_negro_transductor`.)*

Las cuatro curvas tienen la forma típica de un resonador piezoeléctrico (modelo de Butterworth–Van Dyke):

1. **De 100 a ~250 kHz**: \|Z\| baja como 1/(ωC₀) y el desfase va de −75° hacia 0°. El elemento es esencialmente la capacidad estática C₀.
2. **Resonancia serie (fr ≈ 255–275 kHz)**: mínimo de impedancia. Es la rama mecánica (L₁C₁R₁) en resonancia, la frecuencia en la que el elemento convierte mejor la energía eléctrica en mecánica.
3. **Zona inductiva (fr–fa)**: el desfase pasa a ser positivo (solo en aire).
4. **Antirresonancia (fa ≈ 320–330 kHz)**: máximo de impedancia.
5. **Modo secundario en torno a ~400 kHz**: mínimo/máximo pequeño en \|Z\| con una "joroba" en el desfase. Indica un segundo modo de vibración, mucho más débil, probablemente un modo lateral/radial del elemento o un modo de las capas del montaje (backing/matching). Aparece en todos los elementos con la misma frecuencia (f2 ≈ 400 ± 8 kHz), así que es una propiedad de la geometría y no un defecto.
6. **Por encima de 450 kHz**: vuelve el comportamiento capacitivo.

**Detalle del modo secundario:** f2 vale 403 ± 9 kHz (left aire), 401 ± 6 kHz (right aire), 403 ± 9 kHz (left agua) y 396 ± 10 kHz (right agua). Prácticamente no cambia entre aire y agua, lo que apunta a un modo poco acoplado a la cara radiante.

### 3.2 Parámetros por transductor (media ± desviación estándar entre elementos)

| Parámetro | Left – aire | Right – aire | Left – agua | Right – agua |
|---|---|---|---|---|
| N.º elementos | 32 | 32 | 31 | 32 |
| **fr (kHz)** | 264,8 ± 7,6 | 272,0 ± 4,8 | 255,4 ± 7,9 | 260,5 ± 11,6 |
| **fa (kHz)** | 320,8 ± 6,6 | 328,2 ± 5,3 | 323,6 ± 5,9 | 329,3 ± 5,2 |
| fa − fr (kHz) | ≈ 56 | ≈ 56 | ≈ 68 | ≈ 69 |
| **Zmin (Ω)** | 536 ± 141 | 488 ± 138 | 1041 ± 108 | 1115 ± 213 |
| **Zmax (kΩ)** | 9,2 ± 2,4 | 13,9 ± 3,7 | 4,7 ± 1,0 | 4,9 ± 1,3 |
| **Zmax/Zmin** | 19 ± 9 | 32 ± 14 | 4,7 ± 1,3 | 4,7 ± 2,2 |
| **k_eff** | 0,56 ± 0,03 | 0,56 ± 0,02 | 0,61 ± 0,04 | 0,61 ± 0,05 |
| **Q_a** | 15 ± 5 | 20 ± 6 | 7,8 ± 1,8 | 8,8 ± 2,8 |
| **φmax (°)** | +32 ± 11 | +44 ± 11 | +2 ± 8 | +1 ± 11 |
| Elementos que cruzan 0° | 32/32 | 32/32 | 20/31 | 12/32 |
| \|Z\| a 150 kHz (kΩ) | 2,74 ± 0,18 | 3,07 ± 0,16 | 2,72 ± 0,14 | 2,78 ± 0,22 |
| \|Z\| a 500 kHz (kΩ) | 1,60 ± 0,15 | 1,94 ± 0,19 | 1,57 ± 0,18 | 1,64 ± 0,22 |

**Coeficiente de variación (CV = σ/media) en aire**, como indicador de uniformidad:

| | fr | fa | Zmin | Zmax | \|Z\| 150 kHz |
|---|---|---|---|---|---|
| Left | 2,9 % | 2,0 % | 26 % | 26 % | 6,7 % |
| Right | 1,8 % | 1,6 % | 28 % | 27 % | 5,3 % |

## 4. Discusión

### 4.1 Frecuencia de trabajo

En aire, los dos transductores tienen la **resonancia serie en torno a 265–272 kHz** y la **antirresonancia en torno a 321–328 kHz**. El right está unos 7 kHz por encima del left en ambas frecuencias, una diferencia pequeña (≈ 2,5 %) que puede venir de diferencias de espesor del cerámico o del montaje (capa de epoxi, backing).

En agua, que es la condición de uso, fr baja a **≈ 255–260 kHz**. Si se busca la máxima conversión electromecánica para emitir, la frecuencia de excitación recomendada está **en el entorno de 255–265 kHz**. Si el criterio es el máximo de recepción (tensión en circuito abierto), conviene trabajar más cerca de fa (~320–330 kHz).

### 4.2 Uniformidad entre elementos

Hay dos tipos de parámetros con un comportamiento muy distinto:

- **Las frecuencias son muy uniformes.** fr y fa varían menos de un 3 % (σ ≈ 5–8 kHz) y el modo secundario también se mantiene alineado. Esto indica que **los elementos son geométricamente muy parecidos** (espesor y dimensiones), es decir, comparten el mismo modo de vibración. Para un array es la condición más importante: todos los canales "suenan" a la misma frecuencia y la conformación de haz por desfase entre canales no se ve degradada por diferencias de frecuencia.

- **Las amplitudes (Zmin, Zmax, Q, φmax) varían bastante, con CV ≈ 25–30 %.** Estas magnitudes dependen de las **pérdidas mecánicas** de cada elemento: calidad del pegado con epoxi, espesor de la capa de adhesivo, contacto con el backing y soldadura de los electrodos. Un elemento con un pegado más rígido o más grueso está más amortiguado: su Zmax baja, su Zmin sube y su desfase máximo es menor. Esto se ve en las gráficas medias como una **banda de ±1σ mucho más ancha alrededor de fa** que en el resto del espectro.

- **Lejos de la resonancia (150 y 500 kHz) la dispersión es pequeña (CV ≈ 5–9 %).** Ahí \|Z\| depende sobre todo de C₀ (área de electrodo, espesor y permitividad), así que **los elementos son eléctricamente equivalentes**. La dispersión en resonancia viene del montaje mecánico, no del cerámico.

**El transductor right es algo mejor que el left:** su Zmax es mayor (13,9 frente a 9,2 kΩ), su Q es mayor (20 frente a 15) y su fr está menos dispersa (σ = 4,8 frente a 7,6 kHz). Dicho de otro modo, los elementos del right están en general menos amortiguados por el montaje y son algo más homogéneos.

**Nota sobre las curvas medias:** el pico medio en las gráficas (≈ 8 kΩ en left y ≈ 12 kΩ en right) es menor que la media de los picos individuales (9,2 y 13,9 kΩ). Como cada elemento tiene su máximo en una frecuencia ligeramente distinta, al promediar frecuencia a frecuencia los picos se "emborronan". Por eso los parámetros de la tabla 3.2 se han sacado de cada elemento por separado.

### 4.3 Elementos atípicos

Se marcan como atípicos los elementos que se alejan más de 2σ de la media o que tienen una resonancia claramente más débil (φmax < 15° en aire).

**Left – aire**

- **Elementos 5, 28 y 30**: resonancia muy amortiguada, con φmax ≈ 9°, Zmax de 4,6–6,4 kΩ y el Zmin más alto (750–930 Ω). Además, el 5 y el 30 tienen la fr más baja (248 kHz). Son los candidatos a un pegado deficiente o a una capa de epoxi más gruesa.
- **Elementos 11, 27, 1 y 19**: respuesta algo más débil que la media (φmax de 14–23°), pero aceptable.
- **Elemento 12 original**: dañado (sin resonancia) y ya sustituido; el 12NEW es normal.

**Right – aire**

- **Elemento 11**: el más débil, con Zmax = 6,3 kΩ, Zmin = 857 Ω y φmax = 18°.
- **Elemento 4**: Zmin alto (882 Ω) y fr baja (262 kHz).
- **Elementos 1 y 12**: algo más débiles (φmax ≈ 24–26°).
- **Elemento 31**: tiene la fr más alta (283 kHz), aunque su resonancia es buena.

**En agua**, los elementos que **no llegan a cruzar 0°** en el desfase son los más amortiguados:

- Left: 5, 6, 7, 11, 18, 19, 23, 25, 27, 28 y 30.
- Right: 20 de 32.

Que los elementos débiles en aire (5, 11, 28 y 30 del left) también estén en esta lista refuerza que son elementos con más pérdidas. Aun así, la correlación entre el Zmax en aire y en agua del mismo elemento es moderada (r ≈ 0,47 en left y 0,33 en right). Con la carga de agua, la respuesta pasa a estar dominada por la radiación y el orden entre elementos no se conserva del todo.

Ningún elemento, aparte del 12 original del left, muestra una ausencia de resonancia, picos espurios o un comportamiento que indique rotura. **Los 64 canales son funcionales.**

### 4.4 Efecto de la carga de agua

Entre aire y agua se observa lo siguiente, en promedio emparejado por elemento:

| Cambio aire → agua | Left | Right |
|---|---|---|
| Δfr (kHz) | −9 ± 7 | −12 ± 12 |
| Δfa (kHz) | +3 ± 5 | +1 ± 5 |
| ΔZmin (Ω) | +500 ± 160 (≈ ×1,9) | +630 ± 230 (≈ ×2,3) |
| ΔZmax (kΩ) | −4,4 ± 2,1 (≈ ×0,5) | −9,1 ± 3,5 (≈ ×0,35) |
| ΔQ_a | −7 ± 5 (≈ ×0,5) | −11 ± 6 (≈ ×0,45) |
| Δφmax (°) | −30 ± 10 | −43 ± 12 |

Interpretación:

1. **Aparece una resistencia de radiación.** El agua (Z ≈ 1,5 MRayl) absorbe energía acústica de la cara del transductor y la radia. En el circuito equivalente esto equivale a añadir una resistencia en serie con la rama mecánica (R₁ aumenta). Por eso **Zmin se duplica** y **Zmax baja a la mitad o a un tercio**: la resonancia se "aplana". Es justo lo que se espera de un transductor que **transfiere energía al medio**. Que este efecto se vea con claridad es una prueba indirecta de que **los elementos están acoplados acústicamente a la cara frontal y radian**.

2. **El ancho de banda aumenta.** Q pasa de ≈ 15–20 a ≈ 8–9, así que el ancho de banda relativo aproximadamente se duplica. Para imagen y pulsos cortos esto es favorable: mejor resolución axial y pulsos más cortos.

3. **Desaparece la zona inductiva.** En aire, todos los elementos tienen desfase positivo entre fr y fa (φmax ≈ +30 a +45°). En agua, el desfase medio apenas llega a 0° y muchos elementos no cruzan. El elemento está tan amortiguado que la rama mecánica ya no compensa la reactancia de C₀. En las gráficas se ve que el pico rojo baja de +28°/+43° a ≈ 0°.

4. **fr baja y fa casi no cambia.** Por eso fa − fr crece de ≈ 56 a ≈ 69 kHz y el k_eff calculado sube de 0,56 a 0,61. Esto **no** significa que el material acople mejor. Con mucha amortiguación, el mínimo de \|Z\| se vuelve ancho y plano y se desplaza respecto a la resonancia mecánica real, así que **k_eff calculado con fr/fa solo es fiable en aire** (k_eff ≈ 0,56). Un valor de este orden es coherente con un elemento piezocerámico en modo espesor con un montaje que añade algo de carga.

5. **Fuera de resonancia nada cambia.** \|Z\| a 150 kHz (2,74 → 2,72 kΩ en left) y a 500 kHz (1,60 → 1,57 kΩ) es prácticamente igual en aire y en agua. Esto confirma que **la capacidad C₀ y el cableado no han cambiado entre campañas de medida** y que todas las diferencias observadas son de origen acústico. También garantiza que la comparación aire/agua es válida aunque las medidas estén separadas varias semanas.

6. **La dispersión en agua.** El CV de Zmax baja ligeramente en left (26 → 21 %) y se mantiene en right (≈ 26 %). Cuando la carga de radiación domina, las diferencias de pérdidas internas entre elementos pesan relativamente menos. En cambio, fr en agua es más dispersa (σ = 8–12 kHz) porque el mínimo es plano y su posición exacta es más sensible al ruido de medida. Lo confirma la baja correlación de fr entre aire y agua del mismo elemento en el right (r ≈ 0,06).

### 4.5 Comparación entre left y right

- En aire, el right tiene resonancias más "vivas" (mayor Zmax, mayor Q y mayor φmax) y frecuencias unos 7 kHz más altas.
- En agua, las diferencias casi desaparecen: Zmin, Zmax, Q y fa son muy parecidos. Bajo carga de agua, la amortiguación por radiación es la misma en ambos (misma cara frontal y mismo medio), así que **en la condición de uso los dos transductores se comportan de forma equivalente**, con un desplazamiento de frecuencia de ≈ 5 kHz (≈ 2 %), poco relevante en la práctica.

## 5. Limitaciones del método

- **Impedancia estimada por resta escalar.** \|Z\| se calcula restando los Vpp de los dos canales sin tener en cuenta el desfase. Esta resta escalar subestima \|Z\| cuando el circuito es reactivo (lejos de resonancia). **Cerca de fr y fa el circuito es casi resistivo** (desfase ≈ 0°), así que precisamente en las frecuencias de interés el error es pequeño. Los valores absolutos de \|Z\| lejos de resonancia, y por tanto cualquier estimación de C₀, deben tomarse como aproximados. Las comparaciones entre elementos y entre condiciones sí son válidas, porque el sesgo es el mismo en todos los casos.
- **Resolución en antirresonancia.** Con Zmax ≈ 15–21 kΩ, la tensión en la resistencia de 1 kΩ baja a ≈ 0,5–0,6 V y la resolución vertical de 8 bits del osciloscopio pasa a limitar la medida. Por eso se repiten valores exactos de Zmax en el right en aire (15 562 Ω, 15 250 Ω…). Los Zmax más altos tienen una incertidumbre del orden del 5–10 %. Además, con R = 1 kΩ y Zmin ≈ 0,4–0,5 kΩ, la sensibilidad en la resonancia serie es buena; para mejorar Zmax convendría una R mayor o ajustar la escala del canal 2.
- **Resolución en frecuencia de 1 kHz.** fr y fa tienen una incertidumbre de ±0,5 kHz por el muestreo, despreciable frente a la dispersión entre elementos (5–8 kHz).
- **Tiempo de estabilización corto** (0,05–0,1 s por punto). Puede dar algún punto aislado incoherente, como el pequeño artefacto a ~535 kHz en la curva de left agua. No afecta a las conclusiones.
- **Medida de left agua incompleta.** Falta el elemento 12 (dañado en ese momento), y el barrido del elemento 14 tiene 498 de los 501 puntos. Esto apenas afecta al promedio.
- **Medida eléctrica, no acústica.** La impedancia eléctrica indica cómo de bien convierte el elemento y cuánta energía entrega a la carga, pero no mide directamente la presión emitida ni la directividad. Para cerrar la caracterización habría que complementarla con una medida con hidrófono.

## 6. Conclusiones

1. Los dos transductores tienen un **modo principal bien definido**. En aire, la resonancia serie está a **265 kHz (left) y 272 kHz (right)** y la antirresonancia a **321 y 328 kHz**. En agua, la resonancia serie baja a **≈ 255–260 kHz**. Hay además un modo secundario débil y común a todos los elementos en ≈ 400 kHz.
2. **Las frecuencias de los 64 elementos son muy uniformes** (CV < 3 %): todos los elementos vibran en el mismo modo y a la misma frecuencia, que es el requisito principal para operar como array.
3. **La amplitud de la resonancia es más dispersa** (CV ≈ 25–30 % en Zmin y Zmax). Esto se atribuye a diferencias de pegado y montaje mecánico, ya que la capacidad eléctrica (fuera de resonancia) es uniforme (CV ≈ 5–7 %). Los elementos más amortiguados son el **5, 28 y 30 del left** y el **11 y 4 del right**. Conviene vigilarlos, o compensarlos en amplitud en la electrónica de excitación/recepción.
4. **En aire, el transductor right está algo menos amortiguado y es más homogéneo que el left.** En agua, los dos se comportan de forma prácticamente equivalente.
5. **La carga de agua produce el efecto esperado de un transductor que radia bien**: Zmin se multiplica por ≈ 2, Zmax se divide por 2–3, el factor Q baja a la mitad (el ancho de banda aproximadamente se duplica) y desaparece la zona inductiva del desfase. Fuera de resonancia la impedancia no cambia, lo que confirma que las diferencias son de origen acústico y que el montaje eléctrico se mantuvo estable entre campañas.
6. El único fallo detectado fue el **elemento 12 del left**, con una respuesta puramente capacitiva (sin resonancia). Se sustituyó y el nuevo elemento (12NEW) tiene una respuesta normal en aire. **Falta medir el 12NEW en agua** para completar el transductor left.

**Frecuencia de trabajo recomendada a partir de estos datos:** ≈ **260 kHz** en agua (máxima transferencia en la resonancia serie), con un ancho de banda útil de varias decenas de kHz gracias a la amortiguación del medio.
