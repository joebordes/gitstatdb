# EU AI Act & GitStatsDB Risk Assessment

**Date:** August 2, 2026  
**Subject:** Assessment of the EU AI Act's impact on software development and risk classification for GitStatsDB (`gitstatdb`).

---

## 1. The EU AI Act (Status as of August 2, 2026)

Today marks a key milestone in the phased rollout of the EU Artificial Intelligence (AI) Act. Following recent updates, such as the Digital Omnibus on AI in July 2026, the regulatory requirements are structured as follows:

### Key Deadlines & Timeline
*   **August 2, 2026 (Today):** Transparency obligations (Article 50) enter into force, alongside the mandate for EU member states to establish AI regulatory sandboxes. Enforcement begins for transparency, general-purpose AI (GPAI) models, and AI literacy.
*   **December 2027:** Compliance obligations for High-Risk AI systems (Annex III) come into force (postponed from original timelines).
*   **August 2028:** Compliance obligations for High-Risk AI systems integrated into products (Annex I) come into force.

### Impact on Software Development
*   **Compliance by Design:** Teams building regulated systems must integrate risk management, data quality governance, and detailed technical logs directly into their software development lifecycle (SDLC).
*   **Transparency:** Any system interacting with humans (like chatbots) or generating synthetic content must make the user aware of the AI interaction or watermark/label the output.
*   **High-Risk Systems:** Systems used in critical sectors (e.g., recruitment, worker monitoring, biometrics, education) must maintain extensive audit trails, risk management processes, and facilitate human-in-the-loop oversight.

---

## 2. GitStatsDB (`gitstatdb`) Product Risk Classification

### Current Risk Level: Out of Scope / Exempt
**GitStatsDB does not qualify as an AI system under the EU AI Act.**

*   **Rationale:** The tool extracts git metadata and calculates software productivity metrics (such as Cycle Time, Review Time, Rework Rate, and Defect Escape Rate) using deterministic, programmatic calculations, regular expressions, and direct database queries. Because it does not use machine learning, neural networks, or autonomous decision-making models to generate predictions or decisions, it is not regulated as an AI system.
*   **Existing Compliance:** Because the tool processes developers' names, emails, and commit histories, it remains fully subject to standard European data protection laws (**GDPR**).

### Future Considerations (High-Risk Classification)
If future development introduces AI capabilities, the classification will change:
*   **The Workplace Exception:** Annex III of the EU AI Act explicitly classifies AI systems used for **monitoring and evaluating the performance and behavior of employees** as **High-Risk**.
*   **Implication:** If GitStatsDB is extended to use machine learning models or Large Language Models (LLMs) to automatically grade code quality, predict developer performance, or make task assignment recommendations, it will immediately be classified as a **High-Risk AI System**. This would subject the tool to strict conformity assessments, data quality standards, mandatory logging, and human oversight enforcement.
