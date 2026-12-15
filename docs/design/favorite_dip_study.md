# Favorite-dip study: is a heavy favorite that falls behind early priced too low? (issue #1309)

Measure only. `tools/dip_study.py` and this note change no setting, size, order or engine path. No keys, no trading.

## Verdict (plain English)

**No edge shown, in any sport, at any favorite threshold.** Buying a heavy favorite at the dip and selling the recovery with a
resting sell does not net a profit after fees in the data we have. The resting sell fills most of the time (80 to 98%), but a +5c
target barely covers the fee on both legs (about 3c per round trip), and the minority of trades that never reach the target lose
more than the winners make. Where we have enough games to judge (NBA, NHL, NFL at 60%+), the mean is negative and the random-moment
control is not beaten. Football 70%+ and 80%+ look slightly positive, but with 51 and 12 games (15 and 3 in the last-30% test) that
is too few to call. **So there is no live strategy proposal in this note.** Writing one would be inventing evidence.

## Data inventory (sample sizes)

| Lens | What | Size |
|---|---|---|
| Recorder (watch-all `bp_mkt`, `bp_path`, ~1 min rows, 21-day retention, no MLB) | NBA 75 games, NCAAF 49, NCAAMB 520, NFL 39, NHL 109 | 2066 settled markets, 276,755 path rows; 382 markets with no path and 104 implied-label markets dropped |
| Public (Kalshi 1-minute candles joined by wall clock to ESPN score timelines) | NBA 1689 games, NFL 465 (469 of 505 matched), NHL 1929 (2029 of 2030 Kalshi games matched) | years of games, but only a one-minute price sample |
| MLB | not covered | no MLB in the recorder (off-season), and the public MLB join was not completed (ESPN match only 33 of 2507 games in the window tried; the 5030-game candle fetch was stopped) |

Not covered also: hockey/baseball/football outside the table, basketball other than NBA from the public lens, and 36 NFL games lost
to a disk-full error during fetch (stored empty, never retried). MLB is the sport Pete expected to be the best case, so this is a
real gap, not a finding.

## Method

- **Trigger:** the favorite's pregame mid is at least 60/65/70/80%, and the opponent scores first, or the favorite trails by N.
- **Dip filter:** price down at least 0/5/10/15c from the pregame mid.
- **Entry:** A0 ask now; A1 the next row's ask (the realistic headline, one minute of delay); M a resting bid.
- **Exit:** a resting sell +3/5/8/12c above entry, horizons 15 min / 45 min / end of game, unfilled trades either held to
  resolution or cut. Compared against holding to resolution.
- **Costs:** Kalshi taker fee `ceil(7*100*q*(1-q))/100` cents on entry and on a filled sell (conservative: maker sells would pay
  less); settlement is free.
- **Pre-registered headline cell:** trigger first, drop 5c, A1, sell +5c, horizon end of game, hold if unfilled. Everything else
  is a sweep (720 to 2880 cells per sport) and is reported as exploration only.
- **Controls:** C1 favorites that never trailed (matched elapsed time), C2 a random in-play moment, C3 a price dip while not behind.
  C1 is chosen with hindsight (a favorite that never trailed nearly always won, so C1 is about +3c with 100% wins). It is a
  deliberately hard bar; C2 and C3 are the fair baselines.
- **Statistics:** game-clustered bootstrap (a game is one sample, not each row), 95% range, no range shown under 20 games. A
  70/30 time-based split: best cell chosen on the first 70% of games, scored on the last 30%. A cell is judgeable only with at
  least 15 train and 30 test games. Verdict "lead" needs 30 or more test games, a range above zero and a win over both controls.
  Fewer than 30 test games always says "n too small".

## Results (cents per contract after both fees, sell +5c headline, all games unless noted)

| source / sport | favorite | games | sell +5c mean c/contract [95% range] | filled | hold to resolution | random-moment control | last 30% of games | verdict |
|---|---|---|---|---|---|---|---|---|
| public NBA | 60%+ | 308 | -7.3 [-10.0, -4.7] | 86% | -1.7 | -3.9 | 87 g, -4.7 | no edge shown |
| public NBA | 65%+ | 237 | -6.1 [-9.5, -3.2] | 89% | -0.2 | -3.7 | 62 g, -3.6 | no edge shown |
| public NBA | 70%+ | 167 | -6.2 [-9.8, -2.8] | 89% | -0.5 | -3.2 | 47 g, -5.3 | no edge shown |
| public NBA | 80%+ | 60 | -5.4 [-12.3, +0.2] | 90% | -2.1 | -0.8 | 11 g, +3.1 | n too small |
| public NFL | 60%+ | 115 | -2.5 [-5.4, +0.1] | 92% | -2.7 | -4.8 | 35 g, -2.5 | no edge shown |
| public NFL | 65%+ | 74 | -0.6 [-3.1, +1.9] | 96% | +4.0 | -3.9 | 21 g, -0.9 | n too small |
| public NFL | 70%+ | 51 | +0.9 [-1.7, +2.2] | 98% | +8.3 | -2.7 | 15 g, +2.0 | n too small |
| public NFL | 80%+ | 12 | +2.6 n/a | 100% | +15.7 | -0.6 | 3 g, +2.8 | n too small |
| public NHL | 60%+ | 301 | -8.5 [-11.0, -6.2] | 80% | -2.0 | -8.9 | 90 g, -7.9 | no edge shown |
| public NHL | 65%+ | 122 | -9.8 [-14.1, -6.3] | 78% | -0.2 | -7.2 | 43 g, -9.0 | no edge shown |
| public NHL | 70%+ | 46 | -6.2 [-13.4, +0.2] | 85% | +4.1 | -4.0 | 12 g, -0.7 | n too small |
| public nhl | 80%+ | 0 | - | - | - | - | - | - |
| recorder NBA | 60%+ | 14 | -6.7 n/a | 86% | -20.6 | -11.9 | 3 g, -20.3 | n too small |
| recorder NBA | 65%+ | 11 | +2.4 n/a | 100% | -18.4 | -13.5 | 2 g, +1.9 | n too small |
| recorder NBA | 70%+ | 8 | +2.7 n/a | 100% | -14.4 | -6.7 | 1 g, +2.1 | n too small |
| recorder NBA | 80%+ | 5 | +3.1 n/a | 100% | -21.9 | -4.3 | 0 g | n too small |
| recorder NCAAF | 60%+ | 19 | -6.0 n/a | 89% | +7.7 | +2.0 | 6 g, -23.9 | n too small |
| recorder NCAAF | 65%+ | 11 | -11.6 n/a | 82% | -3.4 | -2.2 | 5 g, -29.0 | n too small |
| recorder NCAAF | 70%+ | 9 | -14.6 n/a | 78% | -11.6 | -2.3 | 5 g, -29.0 | n too small |
| recorder NCAAF | 80%+ | 8 | -16.7 n/a | 75% | -4.2 | +3.8 | 4 g, -36.8 | n too small |
| recorder NCAAMB | 60%+ | 90 | -4.5 [-9.3, +0.4] | 81% | -3.8 | -4.5 | 21 g, -12.5 | n too small |
| recorder NCAAMB | 65%+ | 71 | -5.7 [-12.8, +0.8] | 79% | -8.0 | -5.5 | 16 g, -13.5 | n too small |
| recorder NCAAMB | 70%+ | 52 | -4.3 [-12.8, +1.8] | 81% | -11.3 | -3.5 | 12 g, -13.9 | n too small |
| recorder NCAAMB | 80%+ | 34 | -8.8 [-20.1, +1.2] | 82% | -19.1 | -3.7 | 6 g, -25.8 | n too small |
| recorder NFL | 60%+ | 13 | -3.0 n/a | 54% | -5.4 | +1.4 | 2 g, -25.1 | n too small |
| recorder NFL | 65%+ | 7 | +2.2 n/a | 57% | -22.5 | +0.0 | 0 g | n too small |
| recorder NFL | 70%+ | 4 | +6.9 n/a | 75% | -22.7 | +3.3 | 0 g | n too small |
| recorder NFL | 80%+ | 1 | +2.9 n/a | 100% | +19.8 | +4.0 | 0 g | n too small |
| recorder NHL | 60%+ | 19 | -1.4 n/a | 74% | +11.5 | +0.2 | 13 g, +1.2 | n too small |
| recorder NHL | 65%+ | 5 | +10.7 n/a | 80% | -14.1 | -4.0 | 3 g, +16.8 | n too small |
| recorder nhl | 70%+ | 0 | - | - | - | - | - | - |
| recorder nhl | 80%+ | 0 | - | - | - | - | - | - |

Reading the table: "hold to resolution" is the same entry held to the end with one fee; "random-moment control" is C2 with the same
exit; "last 30% of games" is the out-of-sample slice (games, mean). Recorder rows whose sample is under 20 games show no range.

### Sweep and out-of-sample

- Cells judgeable (15 train and 30 test games) and their fate: public NBA 2000 judgeable, 12 positive on train, **0 positive on test**;
  public NFL 360 judgeable, **0 positive on train**; public NHL 480 judgeable, 11 positive on train, 10 on test (the best pick:
  65%+, drop 15c, sell +12c, 15 min: +4.5c, range -7.5 to +16.8 on 43 test games, which does not clear zero and loses to control
  C1, so **no edge shown**); recorder NCAAMB 300 judgeable, 0 positive on train. Other recorder sports have no judgeable cell.
- Cells are strongly correlated (same games, neighbouring targets), so "10 of 11 stayed positive" in NHL is far weaker than it
  sounds, and the pick's range includes zero.

### Why it does not work (mechanism)

- The +5c sell fills 80 to 98% of the time, so the idea of a recovery is true; the problem is the price of the recovery. Fees take
  about 3c of the 5c, and a filled trade nets about +2c while an unfilled one gets held to resolution and loses on average.
- Hold to resolution is close to break-even in NBA and NHL (-2 to +0c, ranges around zero), which says the dip is roughly fairly
  priced: the favorite does recover about as often as the price implies.
- The control that matters, a random in-play moment, loses about as much as the dip entries in NBA (-3.9c vs -7.3c) and NHL
  (-8.9c vs -8.5c). The dip is not special; being in the market with this exit and these fees is the cost.

## Limitations

1. One-minute price samples. A dip that lasts under a minute, or a sell that would have filled between samples, is missed or
   mis-timed. This could hide a real edge in fast sports (hockey, baseball); it would not create one.
2. Taker fee charged on both legs is conservative for a resting sell. A maker exit would help by up to about 1c per trade, which
   is not enough to turn the NBA, NHL or NFL 60%+ rows positive (they are -2.5 to -9.8c).
3. Public candles are last-trade, not bid/ask; the tool builds an ask from the candle and the recorder lens is the only true
   bid/ask check, and it is small.
4. Recorder is three weeks, one slice of the year; NCAAMB is most of it.
5. The 36 NFL games lost to a disk error; MLB not covered (above). Football 70%+ and 80%+ are positive but tiny and should be the
   first thing re-measured when more NFL data accrues.
6. Many cells were swept; the headline cell is the only pre-registered one. A positive sweep cell is a hypothesis, not a result.

## What would change the answer

A real lead would need: 30 or more test games, a range clear of zero, and a win over C1 and C2, at one cell chosen on the earlier
games. Most promising places to re-run, in order: NFL 70%+ with another season of data, MLB once a season is in the recorder (the
tool's `fetch` and `report` already handle it), and a finer-grained price source for hockey. `python3 tools/dip_study.py report
--db <copy> --public NBA NFL NHL` reproduces this note; local copies live outside the repo in `~/dev/research/dip-study`.

## Live strategy proposal

None. The evidence is not positive, so no resting-sell per-game strategy, outer limits or kill switch is proposed.
