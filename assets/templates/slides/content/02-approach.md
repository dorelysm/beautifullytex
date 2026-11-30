# Approach

## Sensor and processing

::: columns
::: column {width=40%}
- Two copper traces on a coated board
- A change in soil water content shifts the oscillator frequency
- Firmware converts counts to a reading
:::
::: column {width=56%}
![Processing stages of the sensor firmware](figures/pipeline.png "Flow diagram with three boxes connected by arrows, standing in for the sensor processing stages.")
:::
:::

## Calibration model

Raw counts $c$ are mapped to volumetric water content $\theta$ with two reference points (air-dry and saturated soil):

$$
\theta = \theta_{\mathrm{dry}} + \frac{c - c_{\mathrm{dry}}}{c_{\mathrm{wet}} - c_{\mathrm{dry}}}\,(\theta_{\mathrm{wet}} - \theta_{\mathrm{dry}})
$$

> [!TIP]
> Take both reference readings with the probe you will actually install.

## Reading the sensor

```python
def to_theta(count, dry, wet, theta_dry=0.02, theta_wet=0.45):
    """Linear two-point calibration."""
    frac = (count - dry) / (wet - dry)
    return theta_dry + frac * (theta_wet - theta_dry)
```
