IC AI Assist — Story 3: Detect Unusual Audit Activity

Story 3 helps an investigator decide which model changes to look at first. It uses the clean synthetic audit records from Story 2 to flag activity that differs from what normally happens. A flag means “worth reviewing,” not “something went wrong.”

How it works





Start with simple rules. For example, flag a change outside the scheduled maintenance window or a burst of updates in a short time.



Turn audit records into measurable signals, called features. Examples include the number of updates in the last hour, whether a change type is new for that model, and how many recent changes failed or were reverted.



Add a basic machine-learning baseline, such as Isolation Forest, to identify unusual combinations of signals. Compare it with the rule-based baseline rather than assuming it is better.



Return a score from 0 to 1 and short reason codes with plain-language explanations. A higher score means the event looks more unusual; it is not the probability that someone made a mistake. Record the detector version, training-data version, feature version, and time the score was produced.

Example

model-001 usually receives one or two updates during its scheduled maintenance window. In a synthetic test, it receives ten updates in one hour outside that window. Story 3 can flag the event for a burst of changes and an update outside the expected window. An approved urgent change might explain both signals.

Story 2 makes this comparison possible: it standardizes timestamps and flags duplicate records so inconsistent time zones or duplicate rows do not create a false spike.

How to verify it





Check that the same input produces the same result with the same detector version and settings.



Check that each flagged event has at least one understandable reason and that the score stays between 0 and 1.



Compare rules and machine learning on the same held-out synthetic events. Where labels exist, report precision (how many flagged events were actually unusual) and recall (how many labeled unusual events were caught). If labels are missing, report that limitation instead of claiming an accuracy result.



Verify that an authorized human reviewer can override a result and record why. Do not treat detector output as a final decision.

Handoff to Story 4

Story 3 identifies what stood out. Story 4 uses that finding as context when an investigator asks what to check next. For example, when Story 3 reports an update outside the maintenance window, Story 4 can find and cite the relevant runbook section on checking for an approved exception. A runbook explains the procedure; it does not prove that an exception was approved for this event.