# Roadmap

Open public work. Each item leaves this file in the release that ships it.

- **R1** Add IMAP IDLE as a latency accelerant behind the heartbeat, with a watchdog that detects a silently stalled socket. Done when: a run on a controlled mailbox reports IDLE-versus-heartbeat latency and the watchdog recovers a dropped connection without missing mail.
- **R2** Watch status changes on existing mail (read, relabel, delete) through a windowed UID re-fetch, so the README limitation on old mail can be lifted. Done when: a controlled mailbox run reports each of the three events once and repeats none on the next tick.
- **R3** Record which topic labels each tick and sweep pass wrote, so a bad taxonomy revision or model run can be undone as one batch. Done when: a batch applied on a controlled mailbox is rolled back as a unit and labels from other batches stay.
