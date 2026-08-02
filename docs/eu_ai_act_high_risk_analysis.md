# EU AI Act: High-Risk System Compliance

When an application is classified as a **High-Risk AI System** under the EU AI Act (Articles 8–15 and 26), compliance shifts from simple feature delivery to implementing strict legal, technical, and operational governance throughout the software lifecycle.

These requirements vary depending on whether you are building the system (**Provider**) or putting it into operational use (**Deployer**).

---

## 1. Technical & Engineering Mandates (Articles 9–15)

If you are building or modifying a high-risk application, your system must fulfill seven core technical requirements:

### A. Ongoing Risk Management System (Article 9)

* **Continuous Assessment:** Establish a documented risk management process that runs continuously across the entire product lifecycle (design $\rightarrow$ deployment $\rightarrow$ monitoring).
* **Mitigation:** Identify known and reasonably foreseeable risks (to health, safety, and fundamental rights) under both intended use and *foreseeable misuse*, then design technical mitigations into the system.

### B. Data Governance & Bias Prevention (Article 10)

* **Dataset Quality:** Training, validation, and testing datasets must be relevant, representative, error-minimized, and complete.
* **Bias Auditing:** You must explicitly audit data for potential discriminatory biases (e.g., demographic skew) and document data collection/annotation methodologies.

### C. Comprehensive Technical Documentation (Article 11 & Annex IV)

* **Audit Trail:** Maintain exhaustive system documentation *prior* to placing the system on the market.
* **Scope:** Must cover architecture, algorithmic logic, model versioning, training metrics, hardware specs, validation test results, and system limits.

### D. Automated Record-Keeping & Logging (Article 12)

* **Traceability:** Implement automatic event-logging mechanisms to ensure full operational traceability.
* **Retention:** System logs must capture execution flows, operational anomalies, and input/output data, maintaining tamper-resistant logs for at least 6 months.

### E. Transparency & User Instructions (Article 13)

* **Instructions for Use:** Provide clear, accessible documentation to downstream users specifying intended capabilities, technical performance thresholds, known failure modes, and operational constraints.

### F. Human Oversight Architecture (Article 14)

* **System Design:** Build interface controls that allow trained humans to effectively oversee the AI.
* **Intervention Options:** Include operational capabilities for human operators to interpret outputs, override recommendations, or trigger an immediate emergency "kill switch" (stop button).

### G. Accuracy, Robustness, & Cybersecurity (Article 15)

* **Resilience:** Validate that the system maintains performance stability and resists adversarial attacks (e.g., prompt injection, data poisoning, model extraction).
* **Feedback Loops:** Prevent feedback loops in continuously learning models that could corrupt system outputs.

---

## 2. Administrative & Operational Obligations

Beyond writing code, high-risk systems require formal administrative validation:

```
┌────────────────────────────────────────────────────────┐
│ 1. Quality Management System (QMS) Implementation      │
├────────────────────────────────────────────────────────┤
│ 2. Conformity Assessment (Self-Audit / Notified Body)  │
├────────────────────────────────────────────────────────┤
│ 3. EU Database Registration                            │
├────────────────────────────────────────────────────────┤
│ 4. CE Marking Attachment                               │
├────────────────────────────────────────────────────────┤
│ 5. Post-Market Monitoring & Incident Reporting         │
└────────────────────────────────────────────────────────┘
```

* **Quality Management System (QMS):** Document operational workflows, software testing protocols, data handling rules, and post-market tracking strategies.
* **Conformity Assessment:** Perform a formal conformity evaluation (either through self-assessment or an accredited third-party "Notified Body," depending on the Annex III category).
* **EU Registration & CE Marking:** Register the application in the official EU database for high-risk AI systems and affix a formal **CE mark** before deployment.
* **Post-Market Monitoring:** Continuously collect operational telemetry. Any serious incident (e.g., severe rights breach or safety failure) must be immediately reported to market surveillance authorities.

---

## 3. High-Risk Compliance Matrix

| Requirement | Implementation Action | Responsible Party |
| --- | --- | --- |
| **Risk Audits** | Continuous threat modeling & risk mitigation logs | System Provider |
| **Data Governance** | Dataset lineage tracking & bias evaluation | Provider / Data Team |
| **System Logging** | Automated, tamper-proof audit logging (min. 6 months) | Provider & Deployer |
| **Human Controls** | Admin dashboard for human review, override, & shutdown | Frontend / Systems Eng |
| **Impact Assessment** | Conduct a Fundamental Rights Impact Assessment (FRIA) | Deployer (Public/Finance/Health) |
| **Incident Reporting** | Notify authorities & provider of serious operational anomalies | Provider & Deployer |

---

# EU AI Act for GitStatsDB + NAO

* **Domain:** HR/Employment & Workers Management (Annex III, Section 4)
* **Strategy:** Wrapping a General-Purpose AI (GPAI) API (e.g., Gemini, GPT, Claude)
* **Role:** Both **Provider** (reselling/distributing) and **Deployer** (internal organization use)

---

## 1. Regulatory Implications of Hashing/Wrapping GPAI APIs

By building a worker-monitoring system on top of a GPAI model and reselling it, you are legally considered the **Provider of a High-Risk AI System** under the EU AI Act (Article 28). 

### Key Implications:
* **Liability Shift:** You inherit the primary legal liability for compliance. The API supplier (e.g., Google, OpenAI) is only responsible for the compliance of the base model, but **you** are responsible for how the model acts in the context of employment monitoring.
* **Self-Assessment Allowed:** Fortunately, for HR/Employment systems (Annex III), you can perform a **Internal Conformity Assessment** (self-audit) and do not need a third-party Notified Body to audit you, provided you conform to the technical guidelines.

---

## 2. Compliance Checklist: As a Provider (Developer & Reseller)

You must design and deliver the application with the following capabilities:

### A. Human Oversight Controls (Article 14)
* **Interface Controls:** Build an administrator interface that allows human overseers to review, ignore, or override the AI’s ratings, evaluations, or recommendations.
* **Kill Switch:** Provide a clear "disable" or "pause" button that completely shuts off the AI evaluation pipeline.

### B. Technical Documentation & instructions (Articles 11 & 13)
* **Instructions for Use:** You must supply clear end-user documentation explaining:
  * The model's intended use and performance thresholds (e.g., accuracy rates, potential biases).
  * Known limitations (e.g., hallucinations, API downtime risks).
  * Guidance on how human supervisors should interpret the metrics.
* **Annex IV Tech Pack:** Maintain technical documentation detailing the API prompting strategy, fine-tuning datasets (if any), system architecture, and cybersecurity protection.

### C. Automated Logging (Article 12)
* **System Logging:** Enable automated event logging within the database. The system must record when evaluations occur, user inputs/outputs, and any API errors or overrides. Keep these logs secure and tamper-resistant.

### D. Registration & CE Marking (Articles 51 & 49)
* **EU Registry:** Register your product details in the official EU database for High-Risk AI systems.
* **CE Mark:** Affix a physical or digital **CE mark** to your application UI or documentation.

---

## 3. Compliance Checklist: As a Deployer (Internal Workplace Use)

When using this system to evaluate your own developers internally, you must satisfy these organizational mandates:

### A. Worker Information & Union Consultation (Article 26)
* **Workplace Consultation:** Prior to deploying the system, you **must consult worker representatives** (e.g., works councils, trade unions) according to national labor laws.
* **Worker Notification:** Inform developers clearly that they are subject to AI-based performance/behavioral evaluations.

### B. Competent Human Overseers (Article 26)
* **Training:** Appoint specific, qualified staff to oversee the system. They must be trained to recognize algorithmic bias, hallucinations, and when to override model suggestions.

### C. Log Retention
* **6-Month Mandate:** Automatically retain the execution logs generated by the system for a minimum of 6 months.

---

## 4. Customized Compliance Matrix

| Requirement | Implementation Action | Responsible Role | Target Deadline |
| :--- | :--- | :--- | :--- |
| **Works Council Consultation** | Present the system to worker representatives and obtain review | **Deployer** | Before Internal Deployment |
| **Worker Consent/Notice** | Publish notification details to employees regarding AI tracking | **Deployer** | Before Internal Deployment |
| **Self-Conformity Assessment** | Audit the system against Annex IV requirements and sign the declaration | **Provider** | Before Commercial Launch |
| **EU Registry Listing** | Upload system metadata to the public EU High-Risk Database | **Provider** | Before Commercial Launch |
| **CE Marking** | Affix CE logo to software licenses, settings menu, or docs | **Provider** | Before Commercial Launch |
| **Human Override Dashboard** | Create user UI allowing admins to override/ignore AI scores | **Provider** | During Development |
| **System Logging** | Set up DB triggers/logging tables to retain telemetry for 6 months | **Provider** (features) / **Deployer** (ops) | During Development |
| **Rights Impact (FRIA)** | Conduct a Fundamental Rights Impact Assessment (if you are a public/finance firm) | **Deployer** | Before Internal Deployment |