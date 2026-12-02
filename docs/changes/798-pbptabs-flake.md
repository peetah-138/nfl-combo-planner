#### Tests: `test_pbptabs` no longer races the game page's own poll (#798)

Section: Testing. Test-only; no product, trading or money-path change.

The "drives absent / odd" part of `tests/suite/test_pbptabs.py` forced a repaint with `S.gameSig=null;drawGame()` and then slept 0.5 to 0.6 s before asserting. `drawGame()` returns at once while the page's own 2-second game poll has a read in flight, and that poll can finish by painting the old answer, so under load the new answer only landed a poll later and the assertion saw the old page. The new helper `repaint_until` re-triggers the repaint and waits until the page actually shows what the new answer makes true (tabs gone, tabs back, the hostile feed text drawn), instead of sleeping.
