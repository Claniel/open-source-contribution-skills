import sys

from friendly_time import format_duration

for value in sys.argv[1:]:
    print(f"{value} -> {format_duration(value)}")
