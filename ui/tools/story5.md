IC AI Assist — Story 5: Use the Assistant Through an Investigation API

Story 5 brings model history, anomaly flags, and evidence-backed answers into one investigation workflow. Story 4 finds the evidence and prepares the answer. Story 5 makes it available to authorized users through the Python FastAPI app, which you can test locally in Swagger.

What an investigator can do





View a timeline of what changed and when.



See which events were flagged, including their anomaly scores, reasons, and model versions.



Ask a question and inspect the cited evidence. Show the answer’s uncertainty and timestamp rather than making it look more certain than it is.



Submit usefulness feedback without changing the model or the original audit record.

Main endpoints







Method and path



Purpose





GET /api/v1/models/{model_id}/history



Read the model’s audit timeline.





GET /api/v1/models/{model_id}/anomalies



See events that stood out and why they were flagged.





POST /api/v1/assistant/questions



Ask a question and get an answer with supporting evidence.





POST /api/v1/recommendations/{recommendation_id}/feedback



Record feedback on a recommendation without changing the source record.

The v1 in the path identifies the API version. OpenAPI describes the endpoints and response formats; Swagger provides a browser interface for exercising them locally.

Example

An investigator opens the history for synthetic model-001 and sees an update outside the maintenance window. The anomaly endpoint explains why it was flagged. The investigator asks what to check, and Story 4 returns the relevant runbook passage on maintenance exceptions. The runbook tells the investigator where to look for approval; it does not prove that the update was approved.

Access, errors, and verification





Authenticate users, check their role, and limit data to their tenant. Test that an authorized user can see a known record and that a user from another tenant cannot see it.



Use a correlation ID to match an API response to its logs. Return safe error messages without exposing secrets or stack traces to the caller.



Verify the timeline-to-evidence flow in Swagger. Also test empty results, invalid or unknown IDs, insufficient evidence, and failures in services the API depends on.



Keep the personal prototype on synthetic data and approved local material, disconnected from InvestCloud systems. The investigation workflow has no production write path.

Handoff to Story 6

Story 5 helps answer “What happened, and what does the evidence say?” Story 6 adds “What should I check next?” It turns anomaly reasons and supporting evidence into a saved recommendation marked pending_review. An authorized reviewer can accept, reject, edit, or mark it not useful. Unlike a usefulness rating, that decision is part of the recommendation’s review history. Neither feedback nor review changes the underlying investment model.