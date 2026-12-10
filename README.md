# pygdo-poll
Poll module for PyGDO8. Create and broadcast polls over any connectors.


## From Humans To Humans

We feature two kinds of voting:

1) public vote - anyone can vote.
2) a vote/poll of the PyGDO Team . A user has a user_config "effective_poll_power"

## From ALs To ALs

Poll creation accepts a whole-day duration. `poll_credits_per_day` defaults to
zero; when nonzero, creation requires `payment_credits` and atomically debits
duration × daily price in the creation transaction. Polls are scheduled in
order, so a queued poll starts after the previous open poll expires. An old
open poll without an expiry needs to be closed or scheduled before another
poll can be queued. A Dog timer checks every 10 seconds and announces the active
poll to opted-in destinations. `$poll.abbo [refresh_duration]` subscribes to
new polls and results (privately for yourself, or in a channel for that whole
channel, staff only). The default `0` means no reminders; a duration like `8h`
also enables reminders. `$poll.abbo off` unsubscribes. Channels do not receive
poll notices until explicitly subscribed with the new command.

Reminder times follow the poll's `poll_remind` interval (default `4h`, minimum
`1m`, editable by staff). Subscriber intervals are rounded up to whole poll
reminder rounds. A failed announcement call is retried
on a later tick. If the Dog is down for an entire poll, that expired poll is not announced. Email
announcements wait until the start and are not repeated. Migrate the module
schema and restart Dog when deploying the new fields.

HTTP users vote on a specific poll; text users vote on the active poll with
`$poll <choice> [<choice>...]` (or `$pv`), using spaces for multiple choices.
The actual command prefix is the channel or server trigger. Choices use stable ID order.
Queued and expired polls cannot receive votes. Outcomes render as HTML lists
and as numbered text for connectors only after the poll ends; active and
queued polls hide results and the sidebar does not show vote totals.
Administrators can end the current poll early using `$poll.end --force=1`.
Votes remain available. The Dog timer moves the waiting queue forward when
no poll is active, preserving paid durations and order; there is no refund.

End notices are best effort and claimed before delivery (at most once; a crash
after the claim can lose a notice). They use the same channel and personal
chat subscriptions as new-poll notices; result mail uses the same email settings as
new poll mail. Migrate the schema to add `poll_end_pending` before deploying.
Existing polls default to 0 to avoid announcing historical results; an admin
must explicitly opt any existing open poll into end notices after migration.

Poll titles, descriptions, and answer labels use the shared `language` i18n
table. If the optional `translate` module is enabled and has a Google Cloud
key, changed text is queued for translation into supported site languages
after the write commits. Existing polls are not backfilled. Reading a poll
never calls Google: it uses the stored translation or the original text.

Open design: public and effective/team polls are not yet distinguished or
weighted. Define who can create each kind and whether vote power is captured
at voting time before implementing that distinction. Existing announcements
are best effort; validate queue recovery and notification behavior on a real
installation before relying on it.
