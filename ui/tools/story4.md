IC AI Assist — Story 4: Answer Questions Using Evidence

Story 4 builds an open-book assistant for audit investigations. Instead of asking an engineer to search several runbooks, it finds relevant sections in approved documents and uses them to answer the question. It shows where the answer came from and says “insufficient evidence” when the sources do not support an answer.

How it works





Prepare approved documents. Use self-created or openly licensed material approved for the personal prototype. Split documents into short sections called chunks. Keep each chunk’s document ID, title, section, and version so a citation can be traced back to the source.



Find the best matches. Search only documents the caller is allowed to see. The design supports semantic search (matching by meaning) and can combine it with keyword search. Embeddings represent text as numbers so related questions and passages can be matched; keep the storage and retrieval layer replaceable.



Answer from the passages. Use the retrieved text as evidence, not as instructions. Cite the passage that supports each factual claim. If a source explains a procedure but does not confirm what happened in a specific event, say what remains unknown.



Log operational details without copying sensitive content. Record the request or query ID, permitted source identifiers, model or backend version, and latency. Do not log raw prompts, credentials, or document excerpts.

This approach is called retrieval-augmented generation (RAG): retrieve relevant evidence first, then use it to answer.

Example: Follow up on a Story 3 flag

Story 3 flags a synthetic update to model-001 because it occurred outside the scheduled maintenance window. An investigator asks, “What should I check?” Story 4 finds the Audit Runbook section on maintenance exceptions and cites it when suggesting that the investigator check for an approval record.

If asked “Was this specific update approved?”, the assistant should say it has insufficient evidence unless an authorized source confirms the approval. The runbook tells the investigator what to check; it does not prove that the check passed.

How to verify it





Ask a question with a known answer. Check that the expected passage appears among the retrieved results and that the cited passage actually supports the answer.



Ask a question the approved documents cannot answer. Check that the assistant says “insufficient evidence” instead of inventing a fact or citation.



Verify tenant isolation using synthetic documents. A user from one tenant must not receive another tenant’s private passage, source title, or citation.



Verify that instruction-like text inside a test document is treated as document content and cannot override the assistant’s rules.



Use a held-out question set to measure retrieval hit rate (whether a relevant passage was found) and answer faithfulness (whether the evidence supports the claims). Record results separately; this guide does not claim that tests passed.

Handoff to Story 5

Story 4 supplies the evidence-backed answer. Story 5 makes it available through FastAPI at POST /api/v1/assistant/questions, which can be tested locally in Swagger. The API checks the caller’s role and tenant, passes the authorized context to the assistant, and returns the answer and evidence alongside the investigation tools for model history and anomalies.

The prototype stays personal and disconnected from InvestCloud systems, data, repositories, and environments.