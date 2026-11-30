# Enfoque

## Sensor y procesamiento

::: columns
::: column {width=40%}
- Dos pistas de cobre sobre una placa con recubrimiento
- Un cambio en el contenido de agua desplaza la frecuencia del oscilador
- El firmware convierte las cuentas en una lectura
:::
::: column {width=56%}
![Etapas de procesamiento del firmware del sensor](figures/pipeline.png "Diagrama de flujo con tres cajas unidas por flechas, que representan las etapas de procesamiento del sensor.")
:::
:::

## Modelo de calibración

Las cuentas brutas $c$ se convierten en contenido volumétrico de agua $\theta$ con dos puntos de referencia (suelo seco y suelo saturado):

$$
\theta = \theta_{\mathrm{seco}} + \frac{c - c_{\mathrm{seco}}}{c_{\mathrm{sat}} - c_{\mathrm{seco}}}\,(\theta_{\mathrm{sat}} - \theta_{\mathrm{seco}})
$$

> [!TIP]
> Toma las dos lecturas de referencia con la sonda que vas a instalar.

::: notes
Insistir en que la calibración la hace el propio jardinero, sin equipo de laboratorio.
:::

## Lectura del sensor

```python
def a_theta(cuentas, seco, sat, theta_seco=0.02, theta_sat=0.45):
    """Calibración lineal de dos puntos."""
    frac = (cuentas - seco) / (sat - seco)
    return theta_seco + frac * (theta_sat - theta_seco)
```
