# An order Kalshi says is still in progress counts as unknown (#1365)

Kalshi can answer `409 order_in_progress` when the same order is still being worked on. The app now marks that "check" and never
sends it again, like a timeout. Before, it read it as "nothing was placed" and a fresh tap could try again.

ROADMAP: none
