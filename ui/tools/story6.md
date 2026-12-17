IC AI Assist — Story 6: Recommend a Next Step and Record Human Review

Story 5 helps an investigator understand what happened. Story 6 suggests what to check next, shows the evidence behind the suggestion, and lets a human reviewer record a decision. Accepting a recommendation does not update an investment model, approve the underlying change, or place a trade.

How it works





Start with an anomaly and its reason codes. These explain why an event was flagged, such as a turnover spike or an update outside a maintenance window.



Look up supporting evidence in approved local documents. If no evidence supports a suggestion, do not present it as actionable.



Save the recommendation as pending_review. Include the suggested action, evidence, reason, confidence and uncertainty, generation time, and model and prompt versions.



Let an authorized reviewer from the same tenant accept, reject, edit, or mark the recommendation not useful. Save the decision as a review event separately from the source audit records. Rejected recommendations stay visible for audit.

Example

The synthetic model model-001 has a turnover spike. The assistant cites the Audit Runbook and suggests comparing the event with the previous approved model version. The reviewer rejects the suggestion as not relevant. Listing recommendations again shows the same recommendation ID with status rejected; the underlying audit record remains unchanged.

How to verify it in Swagger







Check



Expected result





Generate with POST /api/v1/models/model-001/recommendations as a tenant-a investigator.



200, with supporting evidence and status pending_review. Copy the recommendation ID.





Submit {"action":"reject","comment":"Not relevant."} to POST /api/v1/recommendations/{recommendation_id}/review as a reviewer from the same tenant.



200, with a review event and status rejected.





Call GET /api/v1/models/model-001/recommendations.



The same ID is still listed as rejected.





Try to review as an investigator or as a reviewer from another tenant, using the real ID.



403 for the investigator; 404 for the foreign tenant without revealing the recommendation.





Generate for synthetic model-empty.



200 with data: [].





Ask the assistant to apply a production change in a local test.



403 with PRODUCTION_MUTATION_BLOCKED.

Run python -m pytest tests/test_story6_api.py -q for the automated checks. If the Story 7 kill switch is installed, enable AI for the local generation test. Keep the server running during the review walkthrough: the prototype’s in-memory recommendation store is cleared on restart.

Guardrails and feedback





The assistant has no production write tools and does not execute tools autonomously. The mutation-intent check is an additional guardrail, not the access boundary.



Rate limits, an evidence-retrieval timeout, context limits, and an allowlist of read-only operations bound the workflow.



Review feedback can inform later evaluation or supervised improvements. It does not retrain the system automatically. Export is a design requirement; verify that your checkout supports it before relying on it.



Use synthetic data and approved local material only. Keep the personal prototype disconnected from InvestCloud systems.

Handoff to Story 7

Story 6 builds the workflow. Story 7 verifies it: check that evidence supports recommendations, test role and tenant isolation with known records, measure latency and errors, and confirm an operator can stop new AI requests without restarting the API. These checks provide evidence for a pilot decision; a working review flow alone is not pilot approval.