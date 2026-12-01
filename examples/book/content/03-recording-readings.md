# Recording readings {#sec:recording}

A reading that is not written down immediately is a memory. Record each value when you take it, in the same place, with the same columns.

## A log that works

Use one row per reading. Keep the date and time, the quantity, the value, the unit, the instrument and the person who took the reading. Follow these steps for each reading:

1. Write the date and time before you read the instrument.
2. Read the value and write it together with its unit.
3. Note the instrument by its label, not by its type.
4. Initial the row. Cross out a mistake with one line instead of erasing it.

> [!WARNING]
> Do not round a reading when you write it down. Round the result later, when you report it.

## Repeat the measurement

One reading shows a value; several show how much the value changes. Take at least three readings under the same conditions and keep all of them, even the ones that look wrong. Remove a reading only when you can name its cause.

The mean of three readings is a simple summary:

```python
readings = [20.1, 20.3, 19.9]
mean = sum(readings) / len(readings)
```

Keep the individual readings next to the mean, so that a reader can see the spread as well as the summary.
