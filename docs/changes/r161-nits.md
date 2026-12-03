# Release 161 review nits

Small tidy-ups from the Release 161 reviews. Nothing is bought, sold, sized or capped differently.

- The "last time the live loop sent a read through a rate-limit pause" clock now starts at minus infinity instead of zero. Before, right after the app started the very first such read could be held back by mistake.
- A Kalshi read that began outside a rate-limit pause and then succeeded no longer wipes a pause that another thread started while that read was running. Only a good read that began after the pause's end time clears it. A test covers the race.
- CLAUDE.md: removed the pointer to a note that no longer exists, and corrected the sentence saying "a good read ends it": only a genuine good read made outside a pause ends it; a read sent through a pause does not.
- The learner window cap's description now says accurately that only the closing-line veto's own share always leaves one pre-game window open; it does not undo the timing skip.
