# Account-read partial record: two hardening items (issue #168)

**Section:** Kalshi rate limits (spending-cap check)

Follow-up to the partial combo record that the spending-cap check may reuse when only the balance request is throttled. Two small items from the review:

- After the record is saved, the engine checks the account-write counter once more and drops the record if a buy or sale stamped the account cache in that tiny gap, so a stale record can never be left behind.
- A new test proves the age handed back is the larger of the monotonic and wall-clock ages (changing the return to the monotonic age alone now fails the test).

No new behaviour for buying, sizing or the cap itself, and nothing prints a figure. Test: `t_acct_partial_cap_read.py`.

Also fixes a flaky boundary check in the same test ("usable exactly at the limit"): it mixed real clocks with float arithmetic at the 20 s edge and could fail on a slow runner. The expiry checks now use fixed, exactly representable values on both the monotonic and wall clocks. The 20 s limit and all production behaviour are unchanged.
