# Method {#sec:method}

## Sensor design

The probe measures the capacitance of two copper traces embedded in a coated printed circuit board. A change in soil water content changes the permittivity around the traces and therefore the oscillator frequency. @fig:flow summarizes the processing stages from raw counts to a calibrated reading.

![Processing stages of the sensor firmware](figures/pipeline.png "Flow diagram with three boxes connected by arrows, standing in for the sensor processing stages."){#fig:flow width=0.9}

## Calibration model

We map the raw oscillator count $c$ to volumetric water content $\theta$ with a linear model fitted at two reference points (air-dry and saturated soil), as in @eq:cal:

$$
\theta = \theta_{\mathrm{dry}} + \frac{c - c_{\mathrm{dry}}}{c_{\mathrm{wet}} - c_{\mathrm{dry}}}\,(\theta_{\mathrm{wet}} - \theta_{\mathrm{dry}})
$$ {#eq:cal}

The full procedure is given in @sec:calibration.
