[![make.fun](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)
[![rank](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/rsronihasan5/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/rank.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)
[![reward](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/rsronihasan5/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/reward.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)

# Tiny Robot Coffee Buddy Art Jam — "Morning Fuel, Tiny Friend"

Entry for the [Tiny Robot Coffee Buddy Art Jam](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f) bounty on [make.fun](https://make.fun).

## The picture

The cutest tiny robot buddy, front and centre: a round cream-white head with
big warm eyes, rosy cheeks and a happy smile, orange ear caps and an antenna
tipped with a glowing ball, cradling a steaming terracotta mug of coffee with
both little orange hands. A cookie waits on a plate and a potted plant sits
beside it on the wooden café table, soft morning light behind. One clear
subject, one warm mood: a little robot who loves its morning coffee.

## How it is made

`main.py` is a pure Python 3 standard-library program. It draws the picture
from scratch with a tiny software rasterizer written in the file itself — no
network, no fonts on disk, no external files, no third-party libraries — and
writes it to `/output/entry.png`. Deterministic, so two runs produce
byte-identical output.

## Running it

```sh
python3 main.py   # writes /output/entry.png (1024x1024, 38,298 bytes, under 1 MiB)
```

## License

MIT — see [LICENSE](LICENSE).
