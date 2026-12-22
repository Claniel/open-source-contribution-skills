# #7: Exactly one hour is shown as "60m"

`format_duration(3600)` returns `60m`. I expected `1h`, because 5400 gives `1h 30m`.

Steps to reproduce:

```text
$ python -m friendly_time 3600
3600 -> 60m
```

friendly-time 0.4.0
