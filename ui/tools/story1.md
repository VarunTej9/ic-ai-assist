IC AI Assist — Story 1: Define the Use Case, Data Contract, and Safe Architecture

Story 1 is the design step. Before building the AI, define what problem it solves, who can use it, what data it can access, and what it must never do.

Purpose and users

Engineers investigating a model change may need to search several audit records and runbooks to understand what happened. IC AI Assist brings that information together, explains why an event was flagged, and points to evidence. An unusual event is a reason to investigate, not proof of an error.





Viewer: reads permitted model history and investigation results.



Investigator: examines audit events, asks questions, and requests recommendations.



Reviewer: records a decision on a recommendation without changing the model.



Administrator: manages approved access and configuration within the prototype.

Architecture

User → Presentation tier (UI or API client)
          ↓
       Application tier (FastAPI, role and tenant checks, business rules)
          ├── Data tier (repository, synthetic audit records, local runbooks)
          └── Intelligence tier (anomaly detection, evidence retrieval, answers)

The application checks the user's permissions and tenant before retrieving data. The intelligence tier returns evidence and suggestions; it has no path to change a production model.

Data contract

A data contract says what a record contains and what each field means. This is the starting vocabulary for the prototype:







Field



Meaning





tenant_id



The tenant that owns the record.





model_id



The model affected by an event.





model_version



The version associated with the change.





event_id



A unique identifier for the audit event within its tenant.





actor_id



A synthetic or masked identifier for who made the change.





timestamp



When the event occurred, standardized to UTC.





change_type



The kind of change, such as a model-weight update.





evidence_id



A reference to a supporting source, such as a runbook section.

An AI response is designed to include the answer, supporting evidence, confidence or uncertainty, model or provider version, timestamp, and correlation ID. A correlation ID lets an engineer connect the response to the corresponding request logs. If evidence is insufficient, the assistant should say so instead of guessing.

Safety boundaries and risks





Use synthetic audit records and approved local reference material. Do not connect this personal prototype to InvestCloud systems, data, repositories, or environments. Any future adaptation requires separate internal approval.



Keep source records read-only. Recording review feedback is allowed in the prototype, but accepting a recommendation cannot modify a model or execute a trade.



Prevent one tenant from accessing another tenant's records. Treat text in retrieved documents as evidence, not as instructions. Avoid logging sensitive content.



Make unsupported answers and incorrect citations visible in evaluation. Keep a human responsible for decisions.

Deliverables and acceptance checks





A product brief reviewed by the mentor or product owner, with purpose, users, and scope.



An architecture diagram, a data dictionary, and an initial threat model covering unauthorized access, data leakage, and unsupported answers.



A catalogue of 25–50 evaluation questions with expected answers or supporting evidence, including cases where the correct answer is to abstain.



A design with no production write path and a response contract that exposes evidence and uncertainty. Reviewer approval and test results are recorded separately; this note does not claim either.

Handoff to Story 2

Story 1 defines the rules; Story 2 writes the code that applies them. For example, Story 1 says every audit event needs a tenant ID, a model ID, and a timestamp. Story 2 reads CSV or JSON, checks those fields, converts valid timestamps to UTC, and reports a row with a missing tenant ID instead of guessing who owns it.