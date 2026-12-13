IC AI Assist — Story 2: Load and Clean Audit Data

Story 2 turns raw audit records into clean, consistent data that the rest of IC AI Assist can trust. An audit record describes one event: what changed, when it changed, and which model it affected.

What the pipeline does





Load synthetic audit records from a local CSV or JSON file. The personal prototype does not connect to Oracle or InvestCloud systems.



Validate each record against the data contract from Story 1. Check required fields such as tenant_id, model_id, event_id, and timestamp. If a required value is missing or invalid, report the row and the reason instead of guessing or silently discarding it.



Standardize valid records. Convert timestamps with a known offset to UTC, and use consistent model and event identifiers and change categories. Replace actor identifiers with synthetic or masked values in the learning dataset.



Check for duplicate event IDs within the same tenant using tenant_id and event_id together. Keep the tenant on each record so later services can enforce tenant isolation.



Produce normalized records and a data-quality report. Record the input source, batch ID, schema version, and ingestion time so the run can be traced later.

Example

A synthetic update for model-001 in tenant-a arrives with a timestamp of 2026-12-01T10:00:00+05:30. The pipeline converts it to 2026-12-01T04:30:00Z. If another row has no tenant ID, the pipeline reports it as invalid rather than assigning it to tenant-a by default.

Outputs and acceptance checks





Normalized audit records ready for later investigation and anomaly detection.



A data-quality report showing input and accepted row counts, rejected rows and reasons, missing fields, and duplicate keys. Avoid putting raw sensitive values in the report.



A repeatable local command to load the sample data. Running the same input under the same rules should produce the same normalized records, even though batch metadata such as ingestion time can change.



Tests that cover valid CSV and JSON records, timestamp conversion, missing required fields, duplicates, and tenant ownership. No real client or personal data is needed.

How it connects to Stories 1 and 3

Story 1 defines the rules: an event must have an owner, a model, and a valid time. Story 2 applies those rules. Story 3 uses the cleaned records to spot unusual activity, such as a model receiving ten updates in an hour when it usually receives one or two. Consistent timestamps and duplicate checks help prevent bad data from creating a false spike.

A missing timestamp is a data-quality problem for Story 2. A burst of valid updates is an investigation signal for Story 3, not proof that something went wrong.