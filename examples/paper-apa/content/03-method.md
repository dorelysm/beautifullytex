# Método {#sec:method}

## Diseño del sensor

La sonda mide la capacitancia de dos pistas de cobre integradas en una placa de circuito impreso recubierta. Un cambio en el contenido de agua del suelo modifica la permitividad alrededor de las pistas y, con ello, la frecuencia del oscilador. @fig:flow resume las etapas de procesamiento desde las cuentas en bruto hasta una lectura calibrada.

![Etapas de procesamiento del firmware del sensor](figures/pipeline.png "Diagrama de flujo con tres cajas unidas por flechas que representan las etapas de procesamiento del sensor."){#fig:flow width=0.7}

## Modelo de calibración

Se asigna la cuenta en bruto del oscilador $c$ al contenido volumétrico de agua $\theta$ mediante un modelo lineal ajustado en dos puntos de referencia (suelo seco al aire y suelo saturado), como en @eq:cal:

$$
\theta = \theta_{\mathrm{seco}} + \frac{c - c_{\mathrm{seco}}}{c_{\mathrm{hum}} - c_{\mathrm{seco}}}\,(\theta_{\mathrm{hum}} - \theta_{\mathrm{seco}})
$$ {#eq:cal}

El procedimiento completo se describe en @sec:calibration.
