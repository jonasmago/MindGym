# Mind Gym research notes

These notes separate published findings, current app behavior and experiments we could run. The proposed studies have no Mind Gym results yet.

## Eye gazing and interbrain synchrony

**When two people feel a moment of connection, do they mark the same moment independently?** A second question is whether anything in the preceding EEG predicts that agreement.

### What other researchers observed

- [Di Bernardi Luft and colleagues (2022)](https://pubmed.ncbi.nlm.nih.gov/35508588/) found greater gamma-band synchrony during eye contact. Friends showed greater between-person synchrony than strangers during eye contact. A group difference cannot identify the instant a particular pair feels connected.
- [Wohltjen and Wheatley (2021)](https://pmc.ncbi.nlm.nih.gov/articles/PMC8449315/) tracked pupils during conversation. Eye contact tended to begin near a peak in pupil synchrony, which then declined. This raises a timing question. Does the feeling precede eye contact? The study measured pupils during conversation. Sustained silent gaze and EEG are different tests.
- [Burgess (2013)](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2013.00881/full) showed how shared stimuli or movements can produce apparent EEG synchrony even in recordings from separate participants. A shared sound, simultaneous blink or smile could mislead us.

### What Mind Gym v1.26 can show

| Display | What the app compares | Timing |
| --- | --- | --- |
| [Synchrony rings](../../index.html) | Both players' selected markers relative to their own resting levels | Live visual feedback |
| [Phase locking](../../hub.py#L329) | Phase alignment in one frequency band against time shifts of the same signals | 60 seconds when available, otherwise 30 seconds |
| [Rising and falling together](../../hub.py#L359) | Correlation between marker histories against time shifts | At least 45 valid pairs sampled every two seconds, up to three minutes of history |

The bridge between the rings means both markers rose above rest. Two unrelated rhythms can do that. The longer comparisons summarize windows. Neither gives a timestamp for felt connection. Repeated threshold crossings in overlapping windows do not count as independent events.

### Proposed first experiment

1. Get consent from both people. Either can pause or stop. Check both headsets and take separate eyes-open baselines. Verify that both tap devices use a common clock and measure their input delay.
2. Alternate short silent rounds of mutual gaze and looking at a fixed point just past the partner. Randomize the order across pairs. Hide the screen and mute feedback so the app cannot cue a shared response.
3. Give each person a quiet button hidden from the other. Ask each to tap once at the first moment they feel a connection. No tap is a valid answer. Save both times relative to round start, including rounds with one or zero taps.
4. Reveal a timeline only after all rounds. Show both taps, the gap between them and the usable portions of each EEG trace. Flag blinks, motion, poor contact and data gaps. A tap marks a report and includes reaction time.
5. Keep recordings local by default. Agree on retention before starting. Publish only aggregate results with consent.

**Primary test.** Before collecting data, choose a tolerance for agreement. For a pilot, try one second. Divide rounds with two taps within that tolerance by all completed rounds. Shuffle one person's round labels within each pair and condition, keeping no-tap rounds. This preserves any tendency to tap early. Compare observed agreement with shuffled agreement and with the control condition. Report counts and uncertainty across pairs.

**Exploratory EEG test.** Choose a band and window before examining results. Compare clean windows ending before the earlier tap with matched intervals at the same elapsed time in other rounds. Exclude button movement and shared cues. Test any prediction on new pairs. Timing agreement alone could be interesting even if EEG adds nothing.

## Work rhythms and breaks

**Deferred research.** Can someone predict when a particular task will go well? This idea adds no tracking or work prompts to Mind Gym.

- [A 2025 review of chronotype and cognitive performance](https://pubmed.ncbi.nlm.nih.gov/40293205/) examines how task performance varies with time of day and individual timing preferences. A personal schedule needs observations from that person.
- [Basner and colleagues (2011)](https://pubmed.ncbi.nlm.nih.gov/22025811/) tested a three-minute vigilance task under sleep deprivation. That evidence does not validate a 30-second productivity score.

Compare equal-length blocks of similar work at different times. Define a finish line first. Record completion, interruptions and next-day rework separately. Test whether optional EEG or sleep measures improve predictions on later days beyond task type, time of day and self-rated energy.

Test encouragement separately. Randomly alternate a brief Galaxy warm-up with quiet rest before starting a task. Measure time to start and progress independently. A visual cue could help someone begin even if it cannot predict performance.
