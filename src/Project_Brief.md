IC AI Assist — Project Brief

Purpose

IC AI Assist is a personal Python prototype that helps engineers investigate unusual changes to investment models. It brings model change history, anomaly flags, and relevant runbook evidence into one workflow so investigators can spend less time searching and more time verifying what happened.

An anomaly is a signal to investigate, not proof of an error. The assistant suggests what to check next; a human decides what to do.

How it works





Prepare data. Load and validate synthetic model records and audit events, standardize fields such as timestamps, and keep records associated with their tenant.



Flag unusual activity. Highlight events that stand out, such as a turnover spike or an update outside a maintenance window. Show the reason so an investigator can verify it.



Find supporting evidence. Search approved local documents before answering. This approach is called retrieval-augmented generation (RAG). Cite the relevant evidence and say when it is insufficient.



Suggest and review a next step. Create an evidence-backed recommendation marked pending_review. An authorized reviewer can accept, reject, edit, or mark it not useful. The review records a decision; it does not change the investment model or place a trade.

How it is built





Python and FastAPI expose versioned endpoints for model history, anomalies, assistant questions, recommendations, and feedback. Swagger is used to test the API locally.



A repository supplies the synthetic records. Separate services handle investigation, document retrieval, recommendation generation, and review. Recommendation and review state is currently held in memory and is lost when the app restarts.



Role and tenant checks restrict API access. Structured logs, correlation IDs, and traces help track requests without logging raw prompts in application telemetry. A runtime kill switch blocks new AI requests without restarting the API.

Example

A synthetic event for model-001 is flagged for a turnover spike. The assistant cites a local runbook and suggests comparing the event with the previous approved model version. An investigator reads the evidence, and a reviewer records whether the suggestion is useful. The source audit record stays unchanged.

Scope and readiness

The project remains personal and isolated. It uses synthetic data and approved local reference material, with no connection to InvestCloud systems, data, repositories, or environments. It is not a trading tool, an approval engine, or a source of investment advice. Any future workplace adaptation requires separate internal approval.

The prototype has tooling for evaluation and operational checks. Pilot readiness is a separate decision based on measured quality, security and privacy checks, and reviewer sign-off.