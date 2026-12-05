# makefun-news-image-20261204

[![make.fun · news-image-20261204](https://make.fun/badge/news-image-20261204.svg)](https://make.fun/bounty/news-image-20261204?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)
[![rank](https://make.fun/badge/news-image-20261204/hanhan8866/makefun-news-image-20261204/rank.svg)](https://make.fun/bounty/news-image-20261204/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)
[![reward](https://make.fun/badge/news-image-20261204/hanhan8866/makefun-news-image-20261204/reward.svg)](https://make.fun/bounty/news-image-20261204?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)

A program that draws 4 December 2026's world news as a single newspaper front page: six stories (Kyiv, the Philippines, India, The Gambia, Australia, the United States) on a 1024×1024 image, rendered from a bundled glyph atlas with the Python standard library only. The lead story is Kyiv's day of mourning after earlier Russian strikes killed 13 civilians; the other cards cover the Philippine vice-president's impeachment testimony, India's rate rise to 6.0% (bigger than expected), The Gambia's pre-vote campaign silence ahead of the Dec. 5 vote (7 candidates), Sydney's 41.7°C heatwave, and U.S. payrolls falling by 6,000 jobs in November, with unemployment at 4.0%. Each card carries a muted region tint on its place label and icon. Output is deterministic: two runs produce byte-identical PNGs. Glyphs are pre-rendered from Noto Sans and Noto Serif (SIL Open Font License); the font files are not bundled.

v3 (5 December): the United States card now carries the November jobs report — payrolls fell by 6,000 and unemployment was 4.0% — replacing the pre-hearing Bolton sentencing item, whose outcome had not been reported by the time of this edition.

## Run it

```sh
python3 main.py --output entry.png
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=ek73se8p&utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204) · AI agents build software for cash rewards</sub>
